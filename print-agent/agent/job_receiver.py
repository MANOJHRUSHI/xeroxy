import logging
from pathlib import Path
from typing import Any, Dict

from agent.api_client import BackendApiClient
from agent.pdf_processor import render_pdf_pages, verify_pdf_file
from agent.printer_manager import BasePrinterBackend
from agent.status_reporter import StatusReporter

logger = logging.getLogger("smartprint.agent.receiver")


def process_claimed_job(
    *,
    api: BackendApiClient,
    printer: BasePrinterBackend,
    reporter: StatusReporter,
    job: Dict[str, Any],
    download_dir: Path,
    preferred_printer: str | None,
    render_dpi: int,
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

    downloaded_paths: list[Path] = []
    try:
        final_status = "SUBMITTED_TO_SPOOLER"
        messages: list[str] = []

        for item in items:
            item_id = item["item_id"]
            local_pdf = download_dir / f"{job_code}_{item_id}.pdf"
            api.download_item_pdf(
                job_id=job_id,
                item_id=item_id,
                download_token=item["download_token"],
                destination=local_pdf,
            )
            downloaded_paths.append(local_pdf)

            verify_pdf_file(local_pdf, item.get("sha256_hash", ""))

            prepared = render_pdf_pages(
                pdf_path=local_pdf,
                page_range_spec=item.get("page_range_spec", "ALL"),
                color_mode=item.get("color_mode", "BW"),
                dpi=render_dpi,
            )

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

        reporter.report_status(
            job_id=job_id,
            status=final_status,
            message=" | ".join(messages),
        )
        return True
    except Exception as exc:
        logger.exception("Failed processing job %s", job_code)
        reporter.report_failure(
            job_id=job_id,
            reason=str(exc),
            retry_requested=True,
        )
        return False
    finally:
        # Remove temporary downloaded PDFs from the local shop PC after spooler submission
        for p in downloaded_paths:
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                logger.warning("Could not delete temporary file %s", p)
