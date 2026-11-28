# Build standalone SmartPrintAgent.exe using PyInstaller
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
.\.venv\Scripts\pyinstaller.exe --noconfirm --onefile --name SmartPrintAgent --paths . agent\main.py
Pop-Location
Write-Output "Built executable under print-agent\dist\SmartPrintAgent.exe"
