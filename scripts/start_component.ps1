param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("backend", "frontend", "agent")]
    [string]$Component,

    [Parameter(Mandatory = $true)]
    [string]$RootDir,

    [switch]$TestMode,
    [switch]$Headless
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path $RootDir).Path
$logsDir = Join-Path $root "logs"
if (-not (Test-Path $logsDir)) {
    New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
}

switch ($Component) {
    "backend" {
        $title = "SmartPrint Backend (:8000)"
        $workDir = Join-Path $root "backend"
        $exe = Join-Path $root "backend\.venv\Scripts\python.exe"
        $argList = @("-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000")
        $psCmd = "`$Host.UI.RawUI.WindowTitle = '$title'; & '$($exe.Replace("'","''"))' -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
        $outLog = Join-Path $logsDir "backend.out.log"
        $errLog = Join-Path $logsDir "backend.err.log"
    }
    "frontend" {
        $title = "SmartPrint Frontend (:5173)"
        $workDir = Join-Path $root "frontend"
        $exe = "npm.cmd"
        $argList = @("run", "dev", "--", "--host", "0.0.0.0", "--port", "5173")
        $psCmd = "`$Host.UI.RawUI.WindowTitle = '$title'; npm.cmd run dev -- --host 0.0.0.0 --port 5173"
        $outLog = Join-Path $logsDir "frontend.out.log"
        $errLog = Join-Path $logsDir "frontend.err.log"
    }
    "agent" {
        $title = "SmartPrint Print Agent"
        $workDir = Join-Path $root "print-agent"
        $exe = Join-Path $root "print-agent\.venv\Scripts\python.exe"
        $argList = @("-m", "agent.main", "--config", "config.yaml")
        if ($TestMode) {
            $argList += "--test-mode"
        }
        $extra = if ($TestMode) { " --test-mode" } else { "" }
        $psCmd = "`$Host.UI.RawUI.WindowTitle = '$title'; & '$($exe.Replace("'","''"))' -m agent.main --config config.yaml$extra"
        $outLog = Join-Path $logsDir "agent.out.log"
        $errLog = Join-Path $logsDir "agent.err.log"
    }
}

if ($Headless) {
    if ($Component -eq "frontend") {
        Start-Process -FilePath "cmd.exe" -ArgumentList @("/c", "npm.cmd run dev -- --host 0.0.0.0 --port 5173") -WorkingDirectory $workDir -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog | Out-Null
    } else {
        Start-Process -FilePath $exe -ArgumentList $argList -WorkingDirectory $workDir -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog | Out-Null
    }
} else {
    Start-Process -FilePath "powershell.exe" -WorkingDirectory $workDir -ArgumentList @(
        "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $psCmd
    ) | Out-Null
}
