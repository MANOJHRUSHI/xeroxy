$pgRoot = "$env:LOCALAPPDATA\Programs\PostgreSQL\16"
$pgCtl = "$pgRoot\pgsql\bin\pg_ctl.exe"
if (Test-Path $pgCtl) {
    & $pgCtl -D "$pgRoot\data" stop -m fast
}
