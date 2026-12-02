@echo off
setlocal EnableExtensions

echo Stopping SmartPrint Backend, Frontend, and Print Agent processes...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$targets = Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and (($_.Name -like 'python*' -and ($_.CommandLine -like '*uvicorn*app.main:app*' -or $_.CommandLine -like '*agent.main*')) -or ($_.Name -like 'node*' -and $_.CommandLine -like '*vite*')) }; " ^
  "foreach ($p in $targets) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue; Write-Output ('Stopped PID ' + $p.ProcessId + ' (' + $p.Name + ')') } catch {} }"

echo Done. (PostgreSQL service left running; run scripts\db-stop.ps1 if you want to stop local PostgreSQL.)
exit /b 0
