# SmartPrint Windows Print Agent

Outbound-only HTTPS Print Agent for Windows 10 and Windows 11 shop computers.

## Features
- Secure device authentication (`X-Device-Code` + `X-Device-Token`)
- Exponential backoff recovery across temporary network disconnections
- SHA-256 verification and `%PDF-` validation on downloaded files
- PyMuPDF (`fitz`) page-range slicing and rasterization (does not rely on `win32print` raw PDF support)
- `SimulatedPrinterBackend` (`--test-mode`) for hardware-free validation
- `WindowsSpoolerBackend` (`pywin32` GDI `CreatePrinterDC` + `DEVMODE` + `ImageWin.Dib`) for Windows printers

## Printer Driver Dependencies & Supported Settings
- Requires a standard Windows 10/11 printer driver installed in Windows Print Spooler (`win32print` + GDI support).
- **Color (`BW` / `COLOR`)**: Applied via `DEVMODE.dmColor` (`DMCOLOR_MONOCHROME` / `DMCOLOR_COLOR`) and grayscale/RGB rendering in PyMuPDF.
- **Duplex (`SINGLE` / `DOUBLE`)**: Applied via `DEVMODE.dmDuplex` (`DMDUP_SIMPLEX` / `DMDUP_VERTICAL`) if the driver reports `DC_DUPLEX`.
- **Paper Size (`A4` / `A3`)**: Applied via `DEVMODE.dmPaperSize` (`DMPAPER_A4` / `DMPAPER_A3`) if the driver reports `DMPAPER_A3` in `DC_PAPERS`.
- If a requested setting (such as A3 or Duplex) is not reported by the printer driver, the agent honestly reports `NEEDS_MANUAL_CHECK` with a warning message rather than falsely claiming `COMPLETED`.

## Running
```powershell
cd c:\Users\LENOVO\Desktop\xerox\print-agent
.\.venv\Scripts\python.exe -m agent.main --config config.yaml --test-mode
```

## Packaging as Windows Executable (PyInstaller)
```powershell
.\.venv\Scripts\pyinstaller.exe --onefile --name SmartPrintAgent agent/main.py
```
