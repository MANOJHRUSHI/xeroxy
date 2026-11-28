import json
import logging
from pathlib import Path
import threading
from typing import Any, Dict, Optional

import httpx

from agent.api_client import BackendApiClient
from agent.pdf_processor import render_pdf_pages, verify_pdf_file
from agent.printer_manager import BasePrinterBackend
from agent.status_reporter import StatusReporter

logger = logging.getLogger("smartprint.agent.receiver")


class LockLostError(RuntimeError):
    """Raised when the agent loses its processing lock while printing a job."""


def _load_progress_state(state_path: Path) -> Dict[str, Any]:
    if not state_path.exists():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        logger.warning("Ignoring unreadable job progress state file %s", state_path)
        return {}


def _save_progress_state(state_path: Path, state: Dict[str, Any]) -> None:
    if not state:
        try:
            state_path.unlink(missing_ok=True)
        except OSError:
            pass
        return
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp_path.replace(state_path)


def process_claimed_job(
    *,
    api: BackendApiClient,
    printer: BasePrinterBackend,
    reporter: StatusReporter,
    job: Dict[str, Any],
    download_dir: Path,
    preferred_printer: str | None,
    render_dpi: int,
    state_file: Optional[Path] = None,
    lock_renew_interval_seconds: float = 60.0,
    spooler_completion_timeout_seconds: float = 120.0,
    spooler_poll_interval_seconds: float = 2.0,
) -> bool:
    """Download, validate, render, print, and report status for a single claimed print job."""
    job_id = job["job_id"]
    job_code = job["job_code"]
    items = job.get("items", [])

    if not items:
        reporter.report_failure(
            job_id=job_id,
            reason="Claimed job has no printable items.",
            retry_requested=False,
        )
        return False

    state_path = state_file or (download_dir / "job_progress.json")
    progress_state = _load_progress_state(state_path)
    job_key = str(job_id)
    completed_items: Dict[str, Dict[str, str]] = dict(progress_state.get(job_key, {}))

    stop_renew = threading.Event()
    lock_lost = threading.Event()

    def _renew_lock_worker() -> None:
        while not stop_renew.wait(lock_renew_interval_seconds):
            try:
                res = api.renew_job_lock(job_id=job_id)
                if isinstance(res, dict) and res.get("lock_lost"):
                    logger.error("Lock lost indicated for job %s; aborting print.", job_code)
                    lock_lost.set()
                    return
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                if status_code in (403, 404, 409):
                    logger.error(
                        "Lost processing lock for job %s (HTTP %s); stopping print job.",
                        job_code,
                        status_code,
                    )
                    lock_lost.set()
                    return
                logger.warning("Transient HTTP error renewing lock for job %s: %s", job_code, exc)
            except Exception as exc:
                logger.warning("Failed renewing lock for job %s: %s", job_code, exc)

    renew_thread = threading.Thread(
        target=_renew_lock_worker,
        name=f"lock-renew-{job_code}",
        daemon=True,
    )
    renew_thread.start()

    downloaded_paths: list[Path] = []
    try:
        final_status = "SUBMITTED_TO_SPOOLER"
        messages: list[str] = []

        for item in items:
            if lock_lost.is_set():
                raise LockLostError(f"Processing lock lost before item {item['item_id']} of job {job_code}.")

            item_id = str(item["item_id"])
            if item_id in completed_items:
                saved_item = completed_items[item_id]
                logger.info(
                    "Skipping already printed item %s for job %s (restored from %s)",
                    item_id,
                    job_code,
                    state_path,
                )
                messages.append(saved_item.get("message", f"Item {item_id} already printed."))
                if saved_item.get("submitted_status") == "NEEDS_MANUAL_CHECK":
                    final_status = "NEEDS_MANUAL_CHECK"
                continue

            local_pdf = download_dir / f"{job_code}_{item_id}.pdf"
            api.download_item_pdf(
                job_id=job_id,
                item_id=item_id,
                download_token=item["download_token"],
                destination=local_pdf,
            )
            downloaded_paths.append(local_pdf)

            if lock_lost.is_set():
                raise LockLostError(f"Processing lock lost before rendering item {item_id} of job {job_code}.")

            verify_pdf_file(local_pdf, item.get("sha256_hash", ""))

            prepared = render_pdf_pages(
                pdf_path=local_pdf,
                page_range_spec=item.get("page_range_spec", "ALL"),
                color_mode=item.get("color_mode", "BW"),
                dpi=render_dpi,
            )

            if lock_lost.is_set():
                raise LockLostError(f"Processing lock lost before printing item {item_id} of job {job_code}.")

            result = printer.print_images(
                job_code=job_code,
                printer_name=preferred_printer,
                images=prepared.rendered_images,
                color_mode=item.get("color_mode", "BW"),
                duplex_mode=item.get("duplex_mode", "SINGLE"),
                paper_size=item.get("paper_size", "A4"),
                copies=int(item.get("copies", 1)),
            )
            messages.append(result.message)
            if result.submitted_status == "NEEDS_MANUAL_CHECK":
                final_status = "NEEDS_MANUAL_CHECK"

            completed_items[item_id] = {
                "submitted_status": result.submitted_status,
                "message": result.message,
            }
            progress_state[job_key] = completed_items
            _save_progress_state(state_path, progress_state)

            if lock_lost.is_set():
                raise LockLostError(f"Processing lock lost after printing item {item_id} of job {job_code}.")

        reporter.report_status(
            job_id=job_id,
            status=final_status,
            message=" | ".join(messages),
        )
        progress_state.pop(job_key, None)
        _save_progress_state(state_path, progress_state)

        if final_status == "SUBMITTED_TO_SPOOLER" and hasattr(printer, "wait_for_spooler_completion"):
            completion = printer.wait_for_spooler_completion(
                job_code=job_code,
                printer_name=preferred_printer,
                timeout_seconds=spooler_completion_timeout_seconds,
                poll_interval_seconds=spooler_poll_interval_seconds,
            )
            if isinstance(completion, tuple) and len(completion) == 2:
                completed_ok, complete_msg = completion
                if completed_ok is True:
                    reporter.report_complete(job_id=job_id, message=complete_msg)
                elif complete_msg:
                    logger.warning("Job %s did not complete in spooler: %s", job_code, complete_msg)
        return True
    except LockLostError as exc:
        logger.error("Aborting job %s cleanly because lock was lost: %s", job_code, exc)
        return False
    except Exception as exc:
        logger.exception("Failed processing job %s", job_code)
        reporter.report_failure(
            job_id=job_id,
            reason=str(exc),
            retry_requested=True,
        )
        return False
    finally:
        stop_renew.set()
        renew_thread.join(timeout=2.0)
        # Remove temporary downloaded PDFs from the local shop PC after spooler submission
        for p in downloaded_paths:
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                logger.warning("Could not delete temporary file %s", p)
