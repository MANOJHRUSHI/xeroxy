param(
    [ValidateSet("all", "python", "node", "postgres")]
    [string]$Component = "all"
)

$ErrorActionPreference = "Stop"

function Refresh-SessionPath {
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $parts = @()
    if ($machinePath) { $parts += $machinePath }
    if ($userPath) { $parts += $userPath }
    $env:Path = ($parts -join ";")
}

function Test-CommandExists {
    param([string]$Name)
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Install-WingetPackage {
    param(
        [string]$PackageId,
        [string]$DisplayName,
        [string[]]$ExtraArgs = @()
    )
    if (-not (Test-CommandExists "winget")) {
        throw "winget is not available on this system. Please install $DisplayName manually."
    }
    Write-Output "[prereq] Installing $DisplayName via winget ($PackageId)..."
    $wingetArgs = @(
        "install",
        "--id", $PackageId,
        "--exact",
        "--silent",
        "--accept-package-agreements",
        "--accept-source-agreements"
    ) + $ExtraArgs
    & winget @wingetArgs
    if ($LASTEXITCODE -ne 0) {
        throw "winget failed to install $DisplayName (exit code $LASTEXITCODE)."
    }
    Refresh-SessionPath
}

function Ensure-Python {
    $pythonOk = $false
    if (Test-CommandExists "python") {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & python -c "import sys; assert sys.version_info >= (3, 10)" 2>$null
        $ok = ($LASTEXITCODE -eq 0)
        $ErrorActionPreference = $prevPref
        if ($ok) { $pythonOk = $true }
    }
    if (-not $pythonOk -and (Test-CommandExists "py")) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & py -3 -c "import sys; assert sys.version_info >= (3, 10)" 2>$null
        $ok = ($LASTEXITCODE -eq 0)
        $ErrorActionPreference = $prevPref
        if ($ok) { $pythonOk = $true }
    }
    if ($pythonOk) {
        Write-Output "[prereq] Python 3.10+ is already available."
        return
    }

    Install-WingetPackage -PackageId "Python.Python.3.12" -DisplayName "Python 3.12" -ExtraArgs @("--scope", "user")
}

function Ensure-Node {
    if ((Test-CommandExists "node") -and (Test-CommandExists "npm.cmd")) {
        Write-Output "[prereq] Node.js and npm are already available."
        return
    }
    Install-WingetPackage -PackageId "OpenJS.NodeJS.LTS" -DisplayName "Node.js LTS"
}

function Get-Postgres16ZipUrl {
    $fallbackVersion = "16.16-2"
    try {
        if (Test-CommandExists "winget") {
            $prevPref = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            $info = & winget show --id PostgreSQL.PostgreSQL.16 --exact 2>$null | Out-String
            $ErrorActionPreference = $prevPref
            if ($info -match "postgresql-(16\.\d+-\d+)-windows-x64\.exe") {
                $ver = $Matches[1]
                return "https://get.enterprisedb.com/postgresql/postgresql-$ver-windows-x64-binaries.zip"
            }
        }
    } catch {}
    return "https://get.enterprisedb.com/postgresql/postgresql-$fallbackVersion-windows-x64-binaries.zip"
}

function Ensure-Postgres {
    $dbStart = Join-Path $PSScriptRoot "db-start.ps1"
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & powershell -NoProfile -ExecutionPolicy Bypass -File $dbStart 2>$null
    $started = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $prevPref
    if ($started) {
        Write-Output "[prereq] PostgreSQL is already installed and running."
        return
    }

    $pgRoot = Join-Path $env:LOCALAPPDATA "Programs\PostgreSQL\16"
    $pgPgsql = Join-Path $pgRoot "pgsql"
    $pgBin = Join-Path $pgPgsql "bin"
    $pgCtl = Join-Path $pgBin "pg_ctl.exe"
    $initdb = Join-Path $pgBin "initdb.exe"
    $pgData = Join-Path $pgRoot "data"

    if (-not (Test-Path $pgCtl)) {
        $zipUrl = Get-Postgres16ZipUrl
        $zipPath = Join-Path $env:TEMP "postgresql-16-windows-x64-binaries.zip"
        Remove-Item -Path $zipPath -Force -ErrorAction SilentlyContinue
        Write-Output "[prereq] Downloading PostgreSQL 16 binaries from $zipUrl ..."
        $oldProgress = $ProgressPreference
        $ProgressPreference = "SilentlyContinue"
        try {
            if (Test-CommandExists "curl.exe") {
                $prevPrefCurl = $ErrorActionPreference
                $ErrorActionPreference = "Continue"
                & curl.exe -fL --retry 2 -o $zipPath $zipUrl
                $curlCode = $LASTEXITCODE
                $ErrorActionPreference = $prevPrefCurl
                if ($curlCode -ne 0 -or -not (Test-Path $zipPath)) {
                    throw "curl.exe failed with exit code $curlCode."
                }
            } else {
                [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                Invoke-WebRequest -Uri $zipUrl -OutFile $zipPath -UseBasicParsing
            }

            New-Item -ItemType Directory -Path $pgRoot -Force | Out-Null
            Write-Output "[prereq] Extracting PostgreSQL 16 into $pgRoot ..."
            $extractedWithTar = $false
            if (Test-CommandExists "tar.exe") {
                $prevPrefTar = $ErrorActionPreference
                $ErrorActionPreference = "Continue"
                & tar.exe -xf $zipPath -C $pgRoot
                $tarCode = $LASTEXITCODE
                $ErrorActionPreference = $prevPrefTar
                if ($tarCode -eq 0 -and (Test-Path $pgCtl)) {
                    $extractedWithTar = $true
                }
            }
            if (-not $extractedWithTar) {
                Expand-Archive -Path $zipPath -DestinationPath $pgRoot -Force
            }
        } finally {
            $ProgressPreference = $oldProgress
            Remove-Item -Path $zipPath -Force -ErrorAction SilentlyContinue
        }

        if (-not (Test-Path $pgCtl)) {
            throw "PostgreSQL extraction completed, but $pgCtl was not found."
        }
    } else {
        Write-Output "[prereq] Found PostgreSQL 16 binaries at $pgPgsql."
    }

    if (-not (Test-Path (Join-Path $pgData "PG_VERSION"))) {
        Write-Output "[prereq] Initializing PostgreSQL 16 data cluster at $pgData ..."
        New-Item -ItemType Directory -Path $pgData -Force | Out-Null
        $pwFile = Join-Path $env:TEMP ("pg_pw_" + [guid]::NewGuid().ToString("N") + ".txt")
        try {
            [System.IO.File]::WriteAllText($pwFile, "postgres", [System.Text.UTF8Encoding]::new($false))
            $prevPref2 = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            & $initdb -D $pgData -U postgres --auth=scram-sha-256 --encoding=UTF8 --locale=C --pwfile=$pwFile
            $initCode = $LASTEXITCODE
            $ErrorActionPreference = $prevPref2
            if ($initCode -ne 0) {
                throw "initdb.exe failed with exit code $initCode."
            }
        } finally {
            Remove-Item -Path $pwFile -Force -ErrorAction SilentlyContinue
        }
    }

    # Ensure pg_bin is on User PATH for convenience (psql, etc.)
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($userPath -notlike "*$pgBin*") {
        $newUserPath = if ($userPath) { "$userPath;$pgBin" } else { $pgBin }
        [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
    }

    & powershell -NoProfile -ExecutionPolicy Bypass -File $dbStart
    if ($LASTEXITCODE -ne 0) {
        throw "PostgreSQL 16 was installed, but failed to start on port 5432."
    }
    Write-Output "[prereq] PostgreSQL 16 installed and running on localhost:5432 (user=postgres, password=postgres)."
}

switch ($Component) {
    "python"   { Ensure-Python }
    "node"     { Ensure-Node }
    "postgres" { Ensure-Postgres }
    "all" {
        Ensure-Python
        Ensure-Node
        Ensure-Postgres
    }
}
