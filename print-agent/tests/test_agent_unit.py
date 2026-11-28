from pathlib import Path
import sys
from unittest.mock import MagicMock, patch

import fitz

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from agent.config import load_config
from agent.pdf_processor import parse_page_range, render_pdf_pages, verify_pdf_file
from agent.printer_manager import SimulatedPrinterBackend, WINDOWS_PRINT_AVAILABLE, WindowsSpoolerBackend


def _make_pdf(path: Path, pages: int) -> bytes:
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Unit Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    path.write_bytes(data)
    return data


def test_pdf_verification_and_rendering(tmp_path):
    pdf_path = tmp_path / "sample.pdf"
    raw = _make_pdf(pdf_path, 4)
    import hashlib

    sha = hashlib.sha256(raw).hexdigest()
    assert verify_pdf_file(pdf_path, sha) == 4
    assert parse_page_range("1, 3-4", 4) == [1, 3, 4]

    prepared = render_pdf_pages(pdf_path=pdf_path, page_range_spec="1,3", color_mode="BW", dpi=100)
    assert prepared.selected_pages == [1, 3]
    assert len(prepared.rendered_images) == 2

    sim = SimulatedPrinterBackend(tmp_path / "sim")
    res = sim.print_images(
        job_code="JOB-UNIT-1",
        printer_name=None,
        images=prepared.rendered_images,
        color_mode="BW",
        duplex_mode="SINGLE",
        paper_size="A4",
        copies=2,
    )
    assert res.submitted_status == "SUBMITTED_TO_SPOOLER"
    assert (tmp_path / "sim" / "JOB-UNIT-1" / "page_1.png").exists()
    assert (tmp_path / "sim" / "JOB-UNIT-1" / "receipt.json").exists()


def test_config_loading_and_override(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "backend_url: https://print.example.com/api/v1\n"
        "device_code: DEV-1234\n"
        "device_token: secret-token-value\n"
        "test_mode: false\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_file, test_mode_override=True)
    assert cfg.test_mode is True
    assert cfg.device_code == "DEV-1234"


def test_windows_spooler_backend_enumeration_and_mocked_gdi(tmp_path, caplog):
    import logging
    from types import SimpleNamespace

    fake_win32con = SimpleNamespace(
        PRINTER_ENUM_LOCAL=2,
        PRINTER_ENUM_CONNECTIONS=4,
        DC_DUPLEX=7,
        DC_COLORDEVICE=32,
        DC_PAPERS=2,
        DM_COPIES=0x100,
        DM_COLOR=0x800,
        DM_DUPLEX=0x1000,
        DM_PAPERSIZE=0x2,
        DMCOLOR_MONOCHROME=1,
        DMCOLOR_COLOR=2,
        DMDUP_SIMPLEX=1,
        DMDUP_VERTICAL=2,
        DMPAPER_A4=9,
        DMPAPER_A3=8,
        HORZRES=8,
        VERTRES=10,
    )

    # Verify DEVMODE + GDI Spooler call sequence safely using Linux-portable mocks
    pdf_path = tmp_path / "gdi.pdf"
    _make_pdf(pdf_path, 2)
    prepared = render_pdf_pages(pdf_path=pdf_path, page_range_spec="ALL", color_mode="COLOR", dpi=72)

    mock_devmode = MagicMock()
    mock_devmode.Fields = 0
    mock_dc = MagicMock()
    mock_dc.GetDeviceCaps.return_value = 1000
    mock_win32print = MagicMock()
    mock_win32print.OpenPrinter.return_value = "HPRINTER"
    mock_win32print.GetPrinter.return_value = {
        "pDevMode": mock_devmode,
        "pPortName": "PORT",
        "pDriverName": "DRV",
    }
    mock_win32print.EnumPrinters.return_value = [(0, "", "Mock HP Printer", "")]
    mock_win32print.DeviceCapabilities.side_effect = [1, 1, [9, 8]]  # duplex, color, A4+A3

    mock_win32gui = MagicMock()
    mock_win32gui.CreateDC.return_value = 9999

    mock_win32ui = MagicMock()
    mock_win32ui.CreateDCFromHandle.return_value = mock_dc

    mock_imagewin = MagicMock()

    with (
        patch("agent.printer_manager.WINDOWS_PRINT_AVAILABLE", True),
        patch("agent.printer_manager.win32con", fake_win32con),
        patch("agent.printer_manager.win32print", mock_win32print),
        patch("agent.printer_manager.win32gui", mock_win32gui),
        patch("agent.printer_manager.win32ui", mock_win32ui),
        patch("agent.printer_manager.ImageWin", mock_imagewin),
        caplog.at_level(logging.INFO, logger="smartprint.agent.printer"),
    ):
        backend = WindowsSpoolerBackend()
        assert backend.list_printers() == ["Mock HP Printer"]
        assert backend.resolve_printer("mock hp printer") == "Mock HP Printer"

        res = backend.print_images(
            job_code="JOB-WIN-1",
            printer_name="Mock HP Printer",
            images=prepared.rendered_images,
            color_mode="COLOR",
            duplex_mode="DOUBLE",
            paper_size="A3",
            copies=3,
        )
        assert res.submitted_status == "SUBMITTED_TO_SPOOLER"
        # Configured DEVMODE passed directly into CreateDC before StartDoc
        mock_win32gui.CreateDC.assert_called_once_with("WINSPOOL", "Mock HP Printer", mock_devmode)
        mock_win32ui.CreateDCFromHandle.assert_called_once_with(9999)
        assert mock_devmode.Copies == 3
        assert mock_devmode.Color == fake_win32con.DMCOLOR_COLOR
        assert mock_devmode.Duplex == fake_win32con.DMDUP_VERTICAL
        assert mock_devmode.PaperSize == fake_win32con.DMPAPER_A3

        # Copies applied in exactly one place (DEVMODE): pages rendered once per job (2 pages, NOT 2*3=6)
        assert mock_dc.StartDoc.called
        assert mock_dc.StartPage.call_count == 2
        assert mock_dc.EndPage.call_count == 2
        assert mock_dc.EndDoc.called
        assert mock_imagewin.Dib.call_count == 2
        assert any("effective print settings" in r.message.lower() and "copies=3" in r.message for r in caplog.records)


def test_multifile_job_partial_failure_skips_completed_items_on_retry(tmp_path):
    import hashlib
    from agent.job_receiver import process_claimed_job
    from agent.printer_manager import PrintExecutionResult

    pdf1 = _make_pdf(tmp_path / "src1.pdf", 1)
    pdf2 = _make_pdf(tmp_path / "src2.pdf", 2)
    sha1 = hashlib.sha256(pdf1).hexdigest()
    sha2 = hashlib.sha256(pdf2).hexdigest()
    item_blobs = {"item-1": pdf1, "item-2": pdf2}

    downloaded_items = []
    printed_page_counts = []
    print_calls = {"count": 0}

    mock_api = MagicMock()

    def fake_download(*, job_id, item_id, download_token, destination):
        downloaded_items.append(item_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(item_blobs[item_id])
        return destination

    mock_api.download_item_pdf.side_effect = fake_download

    mock_printer = MagicMock()

    def fake_print(*, job_code, printer_name, images, color_mode, duplex_mode, paper_size, copies):
        print_calls["count"] += 1
        # Fail once on the second item's first print attempt
        if print_calls["count"] == 2:
            raise RuntimeError("Transient printer spooler error")
        printed_page_counts.append(len(images))
        return PrintExecutionResult(
            submitted_status="SUBMITTED_TO_SPOOLER",
            printer_name="MockPrinter",
            pages_rendered=len(images),
            copies=copies,
            message=f"Printed {len(images)} page(s)",
            warnings=[],
        )

    mock_printer.print_images.side_effect = fake_print
    mock_reporter = MagicMock()

    job_payload = {
        "job_id": "job-multi-1",
        "job_code": "JOB-MULTI-1",
        "items": [
            {
                "item_id": "item-1",
                "sha256_hash": sha1,
                "page_range_spec": "ALL",
                "color_mode": "BW",
                "duplex_mode": "SINGLE",
                "paper_size": "A4",
                "copies": 1,
                "download_token": "tok-1",
            },
            {
                "item_id": "item-2",
                "sha256_hash": sha2,
                "page_range_spec": "ALL",
                "color_mode": "BW",
                "duplex_mode": "SINGLE",
                "paper_size": "A4",
                "copies": 1,
                "download_token": "tok-2",
            },
        ],
    }

    dl_dir = tmp_path / "downloads"
    # Attempt 1: item-1 succeeds, item-2 fails
    first_ok = process_claimed_job(
        api=mock_api,
        printer=mock_printer,
        reporter=mock_reporter,
        job=job_payload,
        download_dir=dl_dir,
        preferred_printer=None,
        render_dpi=72,
    )
    assert first_ok is False
    mock_reporter.report_failure.assert_called_once()
    assert (dl_dir / "job_progress.json").exists()

    # Attempt 2 (retry): item-1 is skipped; only item-2 prints
    second_ok = process_claimed_job(
        api=mock_api,
        printer=mock_printer,
        reporter=mock_reporter,
        job=job_payload,
        download_dir=dl_dir,
        preferred_printer=None,
        render_dpi=72,
    )
    assert second_ok is True
    mock_reporter.report_status.assert_called_once()
    # Item 1 downloaded once and printed once; Item 2 downloaded twice, succeeded once
    assert downloaded_items == ["item-1", "item-2", "item-2"]
    assert printed_page_counts == [1, 2]
    assert not (dl_dir / "job_progress.json").exists()


def test_lock_renewal_runs_periodically_and_stops_printing_when_lock_lost(tmp_path):
    import hashlib
    import time
    import httpx
    from agent.job_receiver import process_claimed_job
    from agent.printer_manager import PrintExecutionResult

    pdf1 = _make_pdf(tmp_path / "lock1.pdf", 1)
    pdf2 = _make_pdf(tmp_path / "lock2.pdf", 1)
    sha1 = hashlib.sha256(pdf1).hexdigest()
    sha2 = hashlib.sha256(pdf2).hexdigest()
    blobs = {"item-a": pdf1, "item-b": pdf2}

    # 1. Background renew-lock runs periodically during slow print and stops once finished
    renew_calls = {"count": 0}
    mock_api_ok = MagicMock()
    mock_api_ok.download_item_pdf.side_effect = (
        lambda *, job_id, item_id, download_token, destination: (
            destination.parent.mkdir(parents=True, exist_ok=True),
            destination.write_bytes(blobs[item_id]),
            destination,
        )[-1]
    )

    def ok_renew(*, job_id):
        renew_calls["count"] += 1
        return {"job_id": job_id, "status": "PROCESSING"}

    mock_api_ok.renew_job_lock.side_effect = ok_renew

    mock_printer_slow = MagicMock()

    def slow_print(*, job_code, printer_name, images, color_mode, duplex_mode, paper_size, copies):
        time.sleep(0.14)
        return PrintExecutionResult(
            submitted_status="SUBMITTED_TO_SPOOLER",
            printer_name="MockPrinter",
            pages_rendered=len(images),
            copies=copies,
            message="Printed slow item",
            warnings=[],
        )

    mock_printer_slow.print_images.side_effect = slow_print
    mock_reporter_ok = MagicMock()

    single_job = {
        "job_id": "job-renew-1",
        "job_code": "JOB-RENEW-1",
        "items": [
            {
                "item_id": "item-a",
                "sha256_hash": sha1,
                "page_range_spec": "ALL",
                "color_mode": "BW",
                "duplex_mode": "SINGLE",
                "paper_size": "A4",
                "copies": 1,
                "download_token": "tok-a",
            }
        ],
    }

    assert (
        process_claimed_job(
            api=mock_api_ok,
            printer=mock_printer_slow,
            reporter=mock_reporter_ok,
            job=single_job,
            download_dir=tmp_path / "dl1",
            preferred_printer=None,
            render_dpi=72,
            lock_renew_interval_seconds=0.04,
        )
        is True
    )
    count_at_finish = renew_calls["count"]
    assert count_at_finish >= 2
    time.sleep(0.08)
    assert renew_calls["count"] == count_at_finish  # Stopped cleanly after finish

    # 2. If renew-lock reports 409 lock lost, remaining items are NOT printed
    downloaded_b = []
    printed_b = []
    mock_api_lost = MagicMock()

    def dl_lost(*, job_id, item_id, download_token, destination):
        downloaded_b.append(item_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(blobs[item_id])
        return destination

    mock_api_lost.download_item_pdf.side_effect = dl_lost

    def lost_renew(*, job_id):
        req = httpx.Request("POST", f"http://localhost/api/v1/agent/jobs/{job_id}/renew-lock")
        resp = httpx.Response(409, request=req, json={"detail": "Job lock has expired."})
        raise httpx.HTTPStatusError("Lock lost", request=req, response=resp)

    mock_api_lost.renew_job_lock.side_effect = lost_renew

    mock_printer_lost = MagicMock()

    def print_lost(*, job_code, printer_name, images, color_mode, duplex_mode, paper_size, copies):
        printed_b.append(job_code)
        time.sleep(0.12)
        return PrintExecutionResult(
            submitted_status="SUBMITTED_TO_SPOOLER",
            printer_name="MockPrinter",
            pages_rendered=len(images),
            copies=copies,
            message="Printed first item",
            warnings=[],
        )

    mock_printer_lost.print_images.side_effect = print_lost
    mock_reporter_lost = MagicMock()

    two_item_job = {
        "job_id": "job-renew-2",
        "job_code": "JOB-RENEW-2",
        "items": [
            {
                "item_id": "item-a",
                "sha256_hash": sha1,
                "page_range_spec": "ALL",
                "color_mode": "BW",
                "duplex_mode": "SINGLE",
                "paper_size": "A4",
                "copies": 1,
                "download_token": "tok-a",
            },
            {
                "item_id": "item-b",
                "sha256_hash": sha2,
                "page_range_spec": "ALL",
                "color_mode": "BW",
                "duplex_mode": "SINGLE",
                "paper_size": "A4",
                "copies": 1,
                "download_token": "tok-b",
            },
        ],
    }

    assert (
        process_claimed_job(
            api=mock_api_lost,
            printer=mock_printer_lost,
            reporter=mock_reporter_lost,
            job=two_item_job,
            download_dir=tmp_path / "dl2",
            preferred_printer=None,
            render_dpi=72,
            lock_renew_interval_seconds=0.03,
        )
        is False
    )
    assert downloaded_b == ["item-a"]  # Never downloaded or printed item-b
    assert printed_b == ["JOB-RENEW-2"]
    mock_reporter_lost.report_status.assert_not_called()


def test_spooler_completion_polling_and_timeout_fallback(tmp_path):
    import hashlib
    from agent.job_receiver import process_claimed_job
    from agent.printer_manager import PrintExecutionResult
    from agent.status_reporter import StatusReporter

    # 1. WindowsSpoolerBackend.wait_for_spooler_completion detects job finishing in EnumJobs
    mock_win32print = MagicMock()
    mock_win32print.JOB_STATUS_ERROR = 0x2
    mock_win32print.JOB_STATUS_OFFLINE = 0x20
    mock_win32print.JOB_STATUS_PAPEROUT = 0x40
    mock_win32print.JOB_STATUS_BLOCKED_DEVQ = 0x200
    mock_win32print.OpenPrinter.return_value = "HPRINTER"
    mock_win32print.EnumPrinters.return_value = [(0, "", "Mock Printer", "")]
    mock_win32print.EnumJobs.side_effect = [
        [{"pDocument": "SmartPrint-JOB-SP-1", "Status": 0}],
        [],
    ]

    with (
        patch("agent.printer_manager.WINDOWS_PRINT_AVAILABLE", True),
        patch("agent.printer_manager.win32print", mock_win32print),
    ):
        backend = WindowsSpoolerBackend()
        ok, msg = backend.wait_for_spooler_completion(
            job_code="JOB-SP-1",
            printer_name="Mock Printer",
            timeout_seconds=2.0,
            poll_interval_seconds=0.01,
        )
        assert ok is True
        assert "finished" in msg.lower()

        # 2. When EnumJobs fails (cannot detect), falls back cleanly to timeout
        mock_win32print.EnumJobs.side_effect = RuntimeError("Spooler RPC unavailable")
        ok_fb, msg_fb = backend.wait_for_spooler_completion(
            job_code="JOB-SP-2",
            printer_name="Mock Printer",
            timeout_seconds=0.03,
            poll_interval_seconds=0.01,
        )
        assert ok_fb is True
        assert "timeout" in msg_fb.lower()

        # 3. Error flag in spooler stops completion instead of marking COMPLETED
        mock_win32print.EnumJobs.side_effect = [
            [{"pDocument": "SmartPrint-JOB-SP-ERR", "Status": 0x2}],
        ]
        ok_err, _ = backend.wait_for_spooler_completion(
            job_code="JOB-SP-ERR",
            printer_name="Mock Printer",
            timeout_seconds=0.5,
            poll_interval_seconds=0.01,
        )
        assert ok_err is False

    # 4. process_claimed_job calls complete_job via StatusReporter when spooler confirms completion
    pdf = _make_pdf(tmp_path / "comp.pdf", 1)
    sha = hashlib.sha256(pdf).hexdigest()
    mock_api = MagicMock()
    mock_api.download_item_pdf.side_effect = (
        lambda *, job_id, item_id, download_token, destination: (
            destination.parent.mkdir(parents=True, exist_ok=True),
            destination.write_bytes(pdf),
            destination,
        )[-1]
    )
    mock_printer = MagicMock()
    mock_printer.print_images.return_value = PrintExecutionResult(
        submitted_status="SUBMITTED_TO_SPOOLER",
        printer_name="Mock Printer",
        pages_rendered=1,
        copies=1,
        message="Submitted",
        warnings=[],
    )
    mock_printer.wait_for_spooler_completion.return_value = (True, "Spooler finished")
    reporter = StatusReporter(mock_api)

    assert (
        process_claimed_job(
            api=mock_api,
            printer=mock_printer,
            reporter=reporter,
            job={
                "job_id": "job-comp-1",
                "job_code": "JOB-COMP-1",
                "items": [
                    {
                        "item_id": "item-c1",
                        "sha256_hash": sha,
                        "page_range_spec": "ALL",
                        "color_mode": "BW",
                        "duplex_mode": "SINGLE",
                        "paper_size": "A4",
                        "copies": 1,
                        "download_token": "tok-c1",
                    }
                ],
            },
            download_dir=tmp_path / "dl_comp",
            preferred_printer="Mock Printer",
            render_dpi=72,
        )
        is True
    )
    mock_api.update_job_status.assert_called_once()
    mock_api.complete_job.assert_called_once_with(job_id="job-comp-1", message="Spooler finished")
