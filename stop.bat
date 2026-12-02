@echo off
setlocal EnableExtensions

echo Stopping SmartPrint Backend, Frontend, and Print Agent processes...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$targets = Get-CimInstance Win32_Process | Where-Object { " ^
  "  $_.ProcessId -ne $PID -and (" ^
  "    ($_.Name -like 'python*' -and ($_.CommandLine -like '*uvicorn*app.main:app*' -or $_.CommandLine -like '*agent.main*')) -or " ^
  "    ($_.Name -like 'node*' -and ($_.CommandLine -like '*vite*' -or $_.CommandLine -like '*smartprint*')) -or " ^
  "    ($_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*npm.cmd run dev*5173*') -or " ^
  "    ($_.Name -eq 'powershell.exe' -and ($_.CommandLine -like '*SmartPrint Backend (:8000)*' -or $_.CommandLine -like '*SmartPrint Frontend (:5173)*' -or $_.CommandLine -like '*SmartPrint Print Agent*'))" ^
  "  )" ^
  "}; " ^
  "if (-not $targets) { Write-Output 'No active SmartPrint processes found.' } " ^
  "foreach ($p in $targets) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue; Write-Output ('Stopped PID ' + $p.ProcessId + ' (' + $p.Name + ')') } catch {} }"

echo Done. (PostgreSQL service left running; run scripts\db-stop.ps1 if you want to stop local PostgreSQL.)
exit /b 0
