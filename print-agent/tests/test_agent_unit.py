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


def test_windows_spooler_backend_enumeration_and_mocked_gdi(tmp_path):
    assert WINDOWS_PRINT_AVAILABLE is True
    backend = WindowsSpoolerBackend()
    printers = backend.list_printers()
    assert isinstance(printers, list)

    # Verify DEVMODE + GDI Spooler call sequence safely using mocks (no physical paper wasted)
    pdf_path = tmp_path / "gdi.pdf"
    _make_pdf(pdf_path, 2)
    prepared = render_pdf_pages(pdf_path=pdf_path, page_range_spec="ALL", color_mode="COLOR", dpi=72)

    mock_devmode = MagicMock()
    mock_devmode.Fields = 0
    mock_dc = MagicMock()
    mock_dc.GetDeviceCaps.return_value = 1000

    with (
        patch("agent.printer_manager.win32print.OpenPrinter", return_value="HPRINTER"),
        patch("agent.printer_manager.win32print.ClosePrinter"),
        patch("agent.printer_manager.win32print.GetPrinter", return_value={"pDevMode": mock_devmode, "pPortName": "PORT", "pDriverName": "DRV"}),
        patch("agent.printer_manager.win32print.EnumPrinters", return_value=[(0, "", "Mock HP Printer", "")]),
        patch("agent.printer_manager.win32print.DeviceCapabilities", side_effect=[1, 1, [9]]),  # duplex=1, color=1, A4=9
        patch("agent.printer_manager.win32ui.CreateDC", return_value=mock_dc),
        patch("agent.printer_manager.ImageWin.Dib") as mock_dib,
    ):
        assert backend.resolve_printer("mock hp printer") == "Mock HP Printer"
        res = backend.print_images(
            job_code="JOB-WIN-1",
            printer_name="Mock HP Printer",
            images=prepared.rendered_images,
            color_mode="COLOR",
            duplex_mode="DOUBLE",
            paper_size="A4",
            copies=2,
        )
        assert res.submitted_status == "SUBMITTED_TO_SPOOLER"
        assert mock_dc.StartDoc.called
        assert mock_dc.StartPage.call_count == 4  # 2 pages x 2 copies
        assert mock_dc.EndPage.call_count == 4
        assert mock_dc.EndDoc.called
        assert mock_dib.call_count == 4
