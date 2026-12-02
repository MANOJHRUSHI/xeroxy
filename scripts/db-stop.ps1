$candidates = @(
    @{ Bin = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\pgsql\bin\pg_ctl.exe"; Data = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\data" },
    @{ Bin = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\bin\pg_ctl.exe"; Data = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\data" }
)
foreach ($cand in $candidates) {
    if ((Test-Path $cand.Bin) -and (Test-Path $cand.Data)) {
        & $cand.Bin -D $cand.Data status 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            & $cand.Bin -D $cand.Data stop -m fast
        }
    }
}
