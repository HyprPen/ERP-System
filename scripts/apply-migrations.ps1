[CmdletBinding()]
param(
    [switch]$Seed,
    [string]$Database = "campuscore",
    [string]$HostName = "127.0.0.1",
    [int]$Port = 54322,
    [string]$User = "postgres"
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$PgLocalScript = Join-Path $PSScriptRoot "pg-local.ps1"
$MigrationsDir = Join-Path $RepoRoot "supabase\migrations"
$SeedFile = Join-Path $RepoRoot "supabase\seed.sql"
$PsqlExe = Join-Path $env:LOCALAPPDATA "CampusCore\postgres\pgsql\bin\psql.exe"

& $PgLocalScript ensure

if (-not (Test-Path $PsqlExe)) {
    throw "psql.exe not found at $PsqlExe after pg-local ensure."
}

$MetaSql = @"
CREATE SCHEMA IF NOT EXISTS _campuscore_meta;
CREATE TABLE IF NOT EXISTS _campuscore_meta.applied_migrations (
    filename TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"@
& $PsqlExe -h $HostName -p $Port -U $User -d $Database -v ON_ERROR_STOP=1 -c $MetaSql | Out-Host
if ($LASTEXITCODE -ne 0) {
    throw "Failed to initialize _campuscore_meta.applied_migrations."
}

if (Test-Path $MigrationsDir) {
    $MigrationFiles = Get-ChildItem -Path $MigrationsDir -Filter "*.sql" -File | Sort-Object Name
} else {
    $MigrationFiles = @()
}

if ($MigrationFiles.Count -eq 0) {
    Write-Host "[apply-migrations] No SQL migration files found in $MigrationsDir."
} else {
    foreach ($File in $MigrationFiles) {
        $SafeName = $File.Name.Replace("'", "''")
        $AlreadyApplied = ((& $PsqlExe -h $HostName -p $Port -U $User -d $Database -tAc "SELECT 1 FROM _campuscore_meta.applied_migrations WHERE filename = '$SafeName';") | Out-String).Trim()
        if ($AlreadyApplied -eq "1") {
            Write-Host "[apply-migrations] Skipping already applied: $($File.Name)"
            continue
        }

        Write-Host "[apply-migrations] Applying $($File.Name) ..."
        & $PsqlExe -h $HostName -p $Port -U $User -d $Database -v ON_ERROR_STOP=1 -f $File.FullName | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "Migration failed: $($File.Name)"
        }

        & $PsqlExe -h $HostName -p $Port -U $User -d $Database -v ON_ERROR_STOP=1 -c "INSERT INTO _campuscore_meta.applied_migrations (filename) VALUES ('$SafeName');" | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to record migration: $($File.Name)"
        }
    }
    Write-Host "[apply-migrations] All migrations applied successfully."
}

if ($Seed) {
    if (Test-Path $SeedFile) {
        Write-Host "[apply-migrations] Applying seed file $SeedFile ..."
        & $PsqlExe -h $HostName -p $Port -U $User -d $Database -v ON_ERROR_STOP=1 -f $SeedFile | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "Seed script failed: $SeedFile"
        }
        Write-Host "[apply-migrations] Seed applied successfully."
    } else {
        Write-Host "[apply-migrations] Seed file not found at $SeedFile; skipping."
    }
}
