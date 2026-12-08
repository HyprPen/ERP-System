[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "stop", "status", "ensure", "psql")]
    [string]$Command = "status",

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

$ErrorActionPreference = "Stop"

$PgVersion = "17.4-1"
$DownloadUrl = "https://get.enterprisedb.com/postgresql/postgresql-$PgVersion-windows-x64-binaries.zip"
$BaseDir = Join-Path $env:LOCALAPPDATA "CampusCore\postgres"
$PgsqlDir = Join-Path $BaseDir "pgsql"
$BinDir = Join-Path $PgsqlDir "bin"
$DataDir = Join-Path $BaseDir "data"
$LogFile = Join-Path $BaseDir "postgres.log"
$ZipPath = Join-Path $BaseDir "postgresql-$PgVersion-windows-x64-binaries.zip"

$PgHost = "127.0.0.1"
$PgPort = 54322
$SuperUser = "postgres"
$AppDb = "campuscore"
$AppRole = "campuscore_app"
$AppPassword = "campuscore_app_dev"

$PgCtlExe = Join-Path $BinDir "pg_ctl.exe"
$InitDbExe = Join-Path $BinDir "initdb.exe"
$PsqlExe = Join-Path $BinDir "psql.exe"
$PgIsReadyExe = Join-Path $BinDir "pg_isready.exe"

function Ensure-PgBinaries {
    if ((Test-Path $PgCtlExe) -and (Test-Path $InitDbExe) -and (Test-Path $PsqlExe) -and (Test-Path $PgIsReadyExe)) {
        return
    }

    if (-not (Test-Path $BaseDir)) {
        New-Item -ItemType Directory -Path $BaseDir -Force | Out-Null
    }

    if (Test-Path $ZipPath) {
        $ZipValid = $false
        try {
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            $Archive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
            $Archive.Dispose()
            $ZipValid = $true
        } catch {
            $ZipValid = $false
        }
        if (-not $ZipValid) {
            Write-Host "[pg-local] Removing incomplete zip cache $ZipPath ..."
            Remove-Item -Path $ZipPath -Force -ErrorAction SilentlyContinue
        }
    }

    if (-not (Test-Path $ZipPath)) {
        $ZipPart = "$ZipPath.part"
        if (Test-Path $ZipPart) { Remove-Item -Path $ZipPart -Force -ErrorAction SilentlyContinue }
        Write-Host "[pg-local] Downloading PostgreSQL $PgVersion binaries to $ZipPath ..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $PrevProgress = $ProgressPreference
        $ProgressPreference = "SilentlyContinue"
        try {
            $WebClient = New-Object System.Net.WebClient
            $WebClient.DownloadFile($DownloadUrl, $ZipPart)
            Move-Item -Path $ZipPart -Destination $ZipPath -Force
        } finally {
            $ProgressPreference = $PrevProgress
            if (Test-Path $ZipPart) { Remove-Item -Path $ZipPart -Force -ErrorAction SilentlyContinue }
        }
    }

    Write-Host "[pg-local] Extracting PostgreSQL binaries to $BaseDir ..."
    if (Test-Path $PgsqlDir) {
        Remove-Item -Path $PgsqlDir -Recurse -Force
    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($ZipPath, $BaseDir)

    if (-not (Test-Path $PgCtlExe)) {
        throw "PostgreSQL extraction failed: $PgCtlExe not found."
    }

    Remove-Item -Path $ZipPath -Force -ErrorAction SilentlyContinue
    Write-Host "[pg-local] PostgreSQL binaries ready at $PgsqlDir"
}

function Ensure-PgCluster {
    Ensure-PgBinaries

    if (Test-Path (Join-Path $DataDir "PG_VERSION")) {
        return
    }

    Write-Host "[pg-local] Initializing UTF-8 PostgreSQL cluster at $DataDir ..."
    & $InitDbExe -D $DataDir -E UTF8 --locale=C -U $SuperUser --auth=trust | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "initdb failed with exit code $LASTEXITCODE"
    }

    $ConfPath = Join-Path $DataDir "postgresql.conf"
    $ConfAppend = @"

# CampusCore local development settings
listen_addresses = '$PgHost'
port = $PgPort
max_connections = 100
"@
    Add-Content -Path $ConfPath -Value $ConfAppend -Encoding ASCII
    Write-Host "[pg-local] Cluster initialized."
}

function Test-PgRunning {
    if (-not (Test-Path $PgIsReadyExe) -or -not (Test-Path (Join-Path $DataDir "PG_VERSION"))) {
        return $false
    }
    & $PgIsReadyExe -h $PgHost -p $PgPort -U $SuperUser -q 2>$null
    return ($LASTEXITCODE -eq 0)
}

function Start-PgServer {
    Ensure-PgCluster

    if (Test-PgRunning) {
        Write-Host "[pg-local] PostgreSQL is already running on ${PgHost}:${PgPort}"
        return
    }

    Write-Host "[pg-local] Starting PostgreSQL on ${PgHost}:${PgPort} ..."
    $PgCtlOutLog = Join-Path $BaseDir "pg_ctl.out.log"
    $PgCtlErrLog = Join-Path $BaseDir "pg_ctl.err.log"
    $PgCtlArgs = "-D `"$DataDir`" -l `"$LogFile`" -o `"-p $PgPort -h $PgHost`" -w -t 120 start"
    $proc = Start-Process -FilePath $PgCtlExe -ArgumentList $PgCtlArgs -RedirectStandardOutput $PgCtlOutLog -RedirectStandardError $PgCtlErrLog -WindowStyle Hidden -PassThru
    $null = $proc.Handle
    if (-not $proc.WaitForExit(120000)) {
        throw "pg_ctl start timed out waiting for pg_ctl.exe to exit"
    }
    if ($proc.ExitCode -ne 0) {
        if (Test-Path $PgCtlErrLog) {
            Get-Content $PgCtlErrLog -Tail 30 | Write-Host
        }
        if (Test-Path $LogFile) {
            Get-Content $LogFile -Tail 30 | Write-Host
        }
        throw "pg_ctl start failed with exit code $($proc.ExitCode)"
    }

    for ($i = 0; $i -lt 30; $i++) {
        if (Test-PgRunning) {
            Write-Host "[pg-local] PostgreSQL is ready on ${PgHost}:${PgPort}"
            return
        }
        Start-Sleep -Milliseconds 300
    }
    throw "PostgreSQL did not become ready in time."
}

function Stop-PgServer {
    if (-not (Test-Path $PgCtlExe) -or -not (Test-Path (Join-Path $DataDir "PG_VERSION"))) {
        Write-Host "[pg-local] PostgreSQL is not initialized."
        return
    }

    if (-not (Test-PgRunning)) {
        Write-Host "[pg-local] PostgreSQL is already stopped."
        return
    }

    Write-Host "[pg-local] Stopping PostgreSQL ..."
    & $PgCtlExe -D $DataDir -m fast -w stop | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "pg_ctl stop failed with exit code $LASTEXITCODE"
    }
    Write-Host "[pg-local] PostgreSQL stopped."
}

function Ensure-DatabaseAndRoles {
    $DbExists = ((& $PsqlExe -h $PgHost -p $PgPort -U $SuperUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$AppDb';") | Out-String).Trim()
    if ($DbExists -ne "1") {
        Write-Host "[pg-local] Creating database '$AppDb' ..."
        & $PsqlExe -h $PgHost -p $PgPort -U $SuperUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $AppDb ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C' TEMPLATE template0;" | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Failed to create database $AppDb" }
    }

    $RoleSql = @"
DO `$`$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '$AppRole') THEN
        CREATE ROLE $AppRole NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS LOGIN PASSWORD '$AppPassword';
    ELSE
        ALTER ROLE $AppRole NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS LOGIN PASSWORD '$AppPassword';
    END IF;
END
`$`$;
"@
    & $PsqlExe -h $PgHost -p $PgPort -U $SuperUser -d $AppDb -v ON_ERROR_STOP=1 -c $RoleSql | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Failed to ensure role $AppRole" }

    Write-Host "[pg-local] Database '$AppDb' and least-privilege role '$AppRole' verified."
}

switch ($Command) {
    "start" {
        Start-PgServer
    }
    "stop" {
        Stop-PgServer
    }
    "status" {
        if (Test-PgRunning) {
            Write-Host "[pg-local] RUNNING on ${PgHost}:${PgPort} (DataDir: $DataDir)"
            exit 0
        } else {
            Write-Host "[pg-local] STOPPED (DataDir: $DataDir)"
            exit 1
        }
    }
    "ensure" {
        Start-PgServer
        Ensure-DatabaseAndRoles
    }
    "psql" {
        Ensure-PgBinaries
        if ($ExtraArgs -and $ExtraArgs.Count -gt 0) {
            & $PsqlExe -h $PgHost -p $PgPort -U $SuperUser -d $AppDb @ExtraArgs
        } else {
            & $PsqlExe -h $PgHost -p $PgPort -U $SuperUser -d $AppDb
        }
        exit $LASTEXITCODE
    }
}
