$ErrorActionPreference = "Continue"

$candidates = @(
    @{ Bin = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\pgsql\bin\pg_ctl.exe"; Data = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\data" },
    @{ Bin = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\bin\pg_ctl.exe"; Data = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\data" },
    @{ Bin = "C:\Program Files\PostgreSQL\16\bin\pg_ctl.exe"; Data = "C:\Program Files\PostgreSQL\16\data" }
)

$stopped = $false
foreach ($cand in $candidates) {
    if ((Test-Path $cand.Bin) -and (Test-Path $cand.Data)) {
        & $cand.Bin -D $cand.Data status 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Output "Stopping PostgreSQL via $($cand.Bin)..."
            & $cand.Bin -D $cand.Data stop -m fast
            $stopped = $true
        }
    }
}

if (-not $stopped) {
    Write-Output "No user-space PostgreSQL instance needed stopping."
}
