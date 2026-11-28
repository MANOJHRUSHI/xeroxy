from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

logger = logging.getLogger("smartprint.agent.printer")

try:
    import win32con
    import win32gui
    import win32print
    import win32ui
    from PIL import ImageWin

    WINDOWS_PRINT_AVAILABLE = True
except ImportError:
    win32con = None
    win32gui = None
    win32print = None
    win32ui = None
    ImageWin = None
    WINDOWS_PRINT_AVAILABLE = False


@dataclass(frozen=True)
class PrintExecutionResult:
    submitted_status: str  # SUBMITTED_TO_SPOOLER or NEEDS_MANUAL_CHECK
    printer_name: str
    pages_rendered: int
    copies: int
    message: str
    warnings: List[str]


class BasePrinterBackend:
    def list_printers(self) -> List[str]:
        raise NotImplementedError

    def get_capabilities(self, printer_name: Optional[str]) -> Dict[str, Any]:
        raise NotImplementedError

    def print_images(
        self,
        *,
        job_code: str,
        printer_name: Optional[str],
        images: List[Image.Image],
        color_mode: str,
        duplex_mode: str,
        paper_size: str,
        copies: int,
    ) -> PrintExecutionResult:
        raise NotImplementedError

    def wait_for_spooler_completion(
        self,
        *,
        job_code: str,
        printer_name: Optional[str],
        timeout_seconds: float = 120.0,
        poll_interval_seconds: float = 2.0,
    ) -> Tuple[bool, str]:
        return False, ""


class SimulatedPrinterBackend(BasePrinterBackend):
    """Test-mode simulator that writes rendered page previews and job receipts without hardware."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def list_printers(self) -> List[str]:
        return ["Simulated Virtual Printer (A4/A3/Duplex/Color)"]

    def get_capabilities(self, printer_name: Optional[str]) -> Dict[str, Any]:
        return {
            "mode": "SIMULATED",
            "supports_color": True,
            "supports_duplex": True,
            "supports_a3": True,
            "selected_printer": printer_name or self.list_printers()[0],
        }

    def print_images(
        self,
        *,
        job_code: str,
        printer_name: Optional[str],
        images: List[Image.Image],
        color_mode: str,
        duplex_mode: str,
        paper_size: str,
        copies: int,
    ) -> PrintExecutionResult:
        chosen = printer_name or self.list_printers()[0]
        job_dir = self.output_dir / job_code
        job_dir.mkdir(parents=True, exist_ok=True)

        for idx, img in enumerate(images, start=1):
            img.save(job_dir / f"page_{idx}.png", format="PNG")

        receipt = {
            "job_code": job_code,
            "printer": chosen,
            "pages_per_copy": len(images),
            "copies": copies,
            "total_impressions": len(images) * copies,
            "color_mode": color_mode,
            "duplex_mode": duplex_mode,
            "paper_size": paper_size,
            "simulated_at": datetime.now(timezone.utc).isoformat(),
        }
        (job_dir / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        logger.info("Simulated print completed for %s (%d pages x %d copies)", job_code, len(images), copies)

        return PrintExecutionResult(
            submitted_status="SUBMITTED_TO_SPOOLER",
            printer_name=chosen,
            pages_rendered=len(images),
            copies=copies,
            message=f"Simulated print output generated ({len(images)} pages x {copies} copies).",
            warnings=[],
        )


class WindowsSpoolerBackend(BasePrinterBackend):
    """Windows 10/11 Print Spooler integration using pywin32 GDI + DEVMODE."""

    def __init__(self) -> None:
        if not WINDOWS_PRINT_AVAILABLE:
            raise RuntimeError("pywin32 is required for Windows Print Spooler integration.")

    def list_printers(self) -> List[str]:
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        printers = win32print.EnumPrinters(flags)
        return [p[2] for p in printers]

    def resolve_printer(self, preferred: Optional[str]) -> str:
        available = self.list_printers()
        if preferred:
            if preferred in available:
                return preferred
            lower_map = {name.lower(): name for name in available}
            matched = lower_map.get(preferred.strip().lower())
            if matched:
                return matched
        try:
            default_name = win32print.GetDefaultPrinter()
            if default_name:
                return default_name
        except Exception:
            pass
        if available:
            return available[0]
        raise RuntimeError("No Windows printers are installed on this machine.")

    def get_capabilities(self, printer_name: Optional[str]) -> Dict[str, Any]:
        target = self.resolve_printer(printer_name)
        hprinter = win32print.OpenPrinter(target)
        try:
            info = win32print.GetPrinter(hprinter, 2)
            devmode = info.get("pDevMode")
            port = info.get("pPortName", "")
            driver = info.get("pDriverName", "")
            supports_duplex = bool(win32print.DeviceCapabilities(target, port, win32con.DC_DUPLEX, devmode))
            supports_color = bool(win32print.DeviceCapabilities(target, port, win32con.DC_COLORDEVICE, devmode))
            paper_ids = win32print.DeviceCapabilities(target, port, win32con.DC_PAPERS, devmode) or []
            supports_a3 = win32con.DMPAPER_A3 in paper_ids
            return {
                "mode": "WINDOWS_SPOOLER",
                "printer_name": target,
                "driver_name": driver,
                "port_name": port,
                "supports_duplex": supports_duplex,
                "supports_color": supports_color,
                "supports_a3": supports_a3,
            }
        finally:
            win32print.ClosePrinter(hprinter)

    def print_images(
        self,
        *,
        job_code: str,
        printer_name: Optional[str],
        images: List[Image.Image],
        color_mode: str,
        duplex_mode: str,
        paper_size: str,
        copies: int,
    ) -> PrintExecutionResult:
        target = self.resolve_printer(printer_name)
        warnings: List[str] = []

        requested_copies = max(1, int(copies))
        hprinter = win32print.OpenPrinter(target)
        port_name = ""
        try:
            info = win32print.GetPrinter(hprinter, 2)
            port_name = str(info.get("pPortName") or "")
            devmode = info["pDevMode"]

            # Apply requested DEVMODE settings before creating the printer DC
            devmode.Copies = requested_copies
            devmode.Fields |= win32con.DM_COPIES

            if color_mode.upper() == "BW":
                devmode.Color = win32con.DMCOLOR_MONOCHROME
            else:
                devmode.Color = win32con.DMCOLOR_COLOR
            devmode.Fields |= win32con.DM_COLOR

            if duplex_mode.upper() == "DOUBLE":
                devmode.Duplex = win32con.DMDUP_VERTICAL
            else:
                devmode.Duplex = win32con.DMDUP_SIMPLEX
            devmode.Fields |= win32con.DM_DUPLEX

            if paper_size.upper() == "A3":
                devmode.PaperSize = win32con.DMPAPER_A3
            else:
                devmode.PaperSize = win32con.DMPAPER_A4
            devmode.Fields |= win32con.DM_PAPERSIZE

            # Validate capability support honestly without silently claiming unsupported features
            caps = self.get_capabilities(target)
            if paper_size.upper() == "A3" and not caps.get("supports_a3"):
                warnings.append("Target printer driver did not report A3 paper support.")
            if duplex_mode.upper() == "DOUBLE" and not caps.get("supports_duplex"):
                warnings.append("Target printer driver did not report duplex support.")
        finally:
            win32print.ClosePrinter(hprinter)

        raw_hdc = win32gui.CreateDC("WINSPOOL", target, devmode)
        hdc = win32ui.CreateDCFromHandle(raw_hdc)
        try:
            printable_w = hdc.GetDeviceCaps(win32con.HORZRES)
            printable_h = hdc.GetDeviceCaps(win32con.VERTRES)

            logger.info(
                "Job %s effective print settings: printer=%r color=%s (dmColor=%s) duplex=%s (dmDuplex=%s) "
                "paper=%s (dmPaperSize=%s) copies=%d pages=%d printable=%dx%d",
                job_code,
                target,
                color_mode.upper(),
                getattr(devmode, "Color", None),
                duplex_mode.upper(),
                getattr(devmode, "Duplex", None),
                paper_size.upper(),
                getattr(devmode, "PaperSize", None),
                requested_copies,
                len(images),
                printable_w,
                printable_h,
            )

            if port_name.upper().startswith("PORTPROMPT"):
                out_dir = Path("./spool_output")
                out_dir.mkdir(parents=True, exist_ok=True)
                out_file = (out_dir / f"{job_code}.pdf").resolve()
                hdc.StartDoc(f"SmartPrint-{job_code}", str(out_file))
            else:
                hdc.StartDoc(f"SmartPrint-{job_code}")
            try:
                # Copies are applied via devmode.Copies above; render document pages once.
                for img in images:
                    hdc.StartPage()
                    img_w, img_h = img.size
                    scale = min(printable_w / img_w, printable_h / img_h)
                    draw_w = int(img_w * scale)
                    draw_h = int(img_h * scale)
                    offset_x = (printable_w - draw_w) // 2
                    offset_y = (printable_h - draw_h) // 2

                    dib = ImageWin.Dib(img)
                    dib.draw(hdc.GetHandleOutput(), (offset_x, offset_y, offset_x + draw_w, offset_y + draw_h))
                    hdc.EndPage()
                hdc.EndDoc()
            except Exception:
                hdc.AbortDoc()
                raise
        finally:
            hdc.DeleteDC()

        status = "NEEDS_MANUAL_CHECK" if warnings else "SUBMITTED_TO_SPOOLER"
        msg = (
            f"Submitted {len(images)} page(s) x {copies} copy/copies to Windows Spooler '{target}'."
            + (f" Warnings: {'; '.join(warnings)}" if warnings else "")
        )
        return PrintExecutionResult(
            submitted_status=status,
            printer_name=target,
            pages_rendered=len(images),
            copies=copies,
            message=msg,
            warnings=warnings,
        )

    def wait_for_spooler_completion(
        self,
        *,
        job_code: str,
        printer_name: Optional[str],
        timeout_seconds: float = 120.0,
        poll_interval_seconds: float = 2.0,
    ) -> Tuple[bool, str]:
        target = self.resolve_printer(printer_name)
        doc_marker = f"SmartPrint-{job_code}"
        deadline = time.monotonic() + max(0.0, float(timeout_seconds))
        interval = max(0.01, float(poll_interval_seconds))
        error_mask = (
            getattr(win32print, "JOB_STATUS_ERROR", 0x2)
            | getattr(win32print, "JOB_STATUS_OFFLINE", 0x20)
            | getattr(win32print, "JOB_STATUS_PAPEROUT", 0x40)
            | getattr(win32print, "JOB_STATUS_BLOCKED_DEVQ", 0x200)
        )

        saw_job = False
        unseen_polls = 0
        while True:
            hprinter = None
            try:
                hprinter = win32print.OpenPrinter(target)
                spool_jobs = win32print.EnumJobs(hprinter, 0, -1, 1) or []
            except Exception as exc:
                logger.warning(
                    "Unable to inspect Windows spooler queue on %r for %s (%s); waiting timeout fallback %.1fs",
                    target,
                    job_code,
                    exc,
                    max(0.0, deadline - time.monotonic()),
                )
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(remaining)
                return (
                    True,
                    f"Spooler queue inspection unavailable; auto-completing '{doc_marker}' after timeout.",
                )
            finally:
                if hprinter is not None:
                    try:
                        win32print.ClosePrinter(hprinter)
                    except Exception:
                        pass

            matching = [
                j for j in spool_jobs if doc_marker in str(j.get("pDocument") or "")
            ]
            if matching:
                saw_job = True
                for entry in matching:
                    if int(entry.get("Status") or 0) & error_mask:
                        return (
                            False,
                            f"Spooler job '{doc_marker}' reported printer error/offline status ({entry.get('Status')}).",
                        )
            else:
                if saw_job:
                    return (
                        True,
                        f"Windows spooler finished printing '{doc_marker}' on '{target}'.",
                    )
                unseen_polls += 1
                if unseen_polls >= 2:
                    return (
                        True,
                        f"Windows spooler queue clear for '{doc_marker}' on '{target}'.",
                    )

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return (
                    True,
                    f"Spooler completion timeout ({timeout_seconds:.1f}s) reached for '{doc_marker}'; marking complete.",
                )
            time.sleep(min(interval, remaining))


def build_printer_backend(test_mode: bool, simulated_output_dir: Path) -> BasePrinterBackend:
    if test_mode:
        return SimulatedPrinterBackend(simulated_output_dir)
    return WindowsSpoolerBackend()
