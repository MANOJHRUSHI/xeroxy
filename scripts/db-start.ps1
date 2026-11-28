$pgRoot = "$env:LOCALAPPDATA\Programs\PostgreSQL\16"
$pgCtl = "$pgRoot\pgsql\bin\pg_ctl.exe"
if (-not (Test-Path $pgCtl)) {
    Write-Error "PostgreSQL binaries not found at $pgCtl"
    exit 1
}
& $pgCtl -D "$pgRoot\data" status 2>$null
if ($LASTEXITCODE -ne 0) {
    & $pgCtl -D "$pgRoot\data" -l "$pgRoot\postgres.log" -o "-p 5432" start
} else {
    Write-Output "PostgreSQL is already running."
}
