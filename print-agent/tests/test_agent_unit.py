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
