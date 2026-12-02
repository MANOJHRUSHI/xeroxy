$ErrorActionPreference = "Stop"

function Test-PortOpen {
    param([string]$HostName = "127.0.0.1", [int]$Port = 5432)
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        $ok = $iar.AsyncWaitHandle.WaitOne(800, $false)
        if ($ok -and $client.Connected) {
            $client.EndConnect($iar) | Out-Null
            $client.Close()
            return $true
        }
        $client.Close()
    } catch {}
    return $false
}

function Wait-PortOpen {
    param([string]$HostName = "127.0.0.1", [int]$Port = 5432, [int]$TimeoutSeconds = 10)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-PortOpen -HostName $HostName -Port $Port) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

if (Test-PortOpen -HostName "127.0.0.1" -Port 5432) {
    Write-Output "PostgreSQL is already running on port 5432."
    exit 0
}

# 1. Try Windows PostgreSQL service (e.g., postgresql-x64-16)
$pgServices = $null
try {
    $pgServices = Get-Service -Name "*postgres*" -ErrorAction Stop
} catch {
    $pgServices = $null
}
if ($pgServices) {
    foreach ($svc in $pgServices) {
        if ($svc.Status -ne "Running") {
            Write-Output "Starting Windows service $($svc.Name)..."
            try {
                Start-Service -Name $svc.Name -ErrorAction Stop
            } catch {
                Write-Warning "Could not start service $($svc.Name) (may require Administrator): $_"
            }
        }
    }
    if (Wait-PortOpen -HostName "127.0.0.1" -Port 5432 -TimeoutSeconds 10) {
        Write-Output "PostgreSQL Windows service is running."
        exit 0
    }
}

# 2. Try user-space or standard PostgreSQL pg_ctl installations
$candidates = @(
    @{ Bin = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\pgsql\bin\pg_ctl.exe"; Data = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\data"; Log = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\postgres.log" },
    @{ Bin = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\bin\pg_ctl.exe"; Data = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\data"; Log = "$env:LOCALAPPDATA\Programs\PostgreSQL\16\postgres.log" },
    @{ Bin = "C:\Program Files\PostgreSQL\16\bin\pg_ctl.exe"; Data = "C:\Program Files\PostgreSQL\16\data"; Log = "$env:TEMP\smartprint_postgres.log" },
    @{ Bin = "C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe"; Data = "C:\Program Files\PostgreSQL\17\data"; Log = "$env:TEMP\smartprint_postgres.log" },
    @{ Bin = "C:\Program Files\PostgreSQL\15\bin\pg_ctl.exe"; Data = "C:\Program Files\PostgreSQL\15\data"; Log = "$env:TEMP\smartprint_postgres.log" }
)

foreach ($cand in $candidates) {
    if ((Test-Path $cand.Bin) -and (Test-Path $cand.Data)) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & $cand.Bin -D $cand.Data status 2>&1 | Out-Null
        $statusCode = $LASTEXITCODE
        if ($statusCode -ne 0) {
            Write-Output "Starting PostgreSQL via $($cand.Bin)..."
            & $cand.Bin -D $cand.Data -l $cand.Log -o "-p 5432" start
        }
        $ErrorActionPreference = $prevPref
        if (Wait-PortOpen -HostName "127.0.0.1" -Port 5432 -TimeoutSeconds 10) {
            Write-Output "PostgreSQL started on port 5432."
            exit 0
        }
    }
}

Write-Error "PostgreSQL is not running on port 5432 and could not be started automatically. Start the PostgreSQL 16 service or install PostgreSQL 16."
exit 1
