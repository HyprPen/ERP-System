[CmdletBinding()]
param(
    [string]$Database = "campuscore",
    [string]$HostName = "127.0.0.1",
    [int]$Port = 54322,
    [string]$User = "postgres"
)

$ErrorActionPreference = "Stop"

$PgLocalScript = Join-Path $PSScriptRoot "pg-local.ps1"
$ApplyMigrationsScript = Join-Path $PSScriptRoot "apply-migrations.ps1"
$PsqlExe = Join-Path $env:LOCALAPPDATA "CampusCore\postgres\pgsql\bin\psql.exe"

Write-Host "[db-reset] Ensuring local PostgreSQL 17.4 is running ..."
& $PgLocalScript ensure

Write-Host "[db-reset] Dropping and recreating database '$Database' ..."
$TerminateSql = "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$Database' AND pid <> pg_backend_pid();"
& $PsqlExe -h $HostName -p $Port -U $User -d postgres -v ON_ERROR_STOP=1 -c $TerminateSql | Out-Host
if ($LASTEXITCODE -ne 0) { throw "Failed to terminate active connections to $Database" }

& $PsqlExe -h $HostName -p $Port -U $User -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $Database;" | Out-Host
if ($LASTEXITCODE -ne 0) { throw "Failed to drop database $Database" }

& $PsqlExe -h $HostName -p $Port -U $User -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $Database ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C' TEMPLATE template0;" | Out-Host
if ($LASTEXITCODE -ne 0) { throw "Failed to create database $Database" }

Write-Host "[db-reset] Applying migrations and seed data ..."
& $ApplyMigrationsScript -Seed -Database $Database -HostName $HostName -Port $Port -User $User

Write-Host "[db-reset] Running post-reset verification checks ..."
$PublicTableCount = (& $PsqlExe -h $HostName -p $Port -U $User -d $Database -tAc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public';").Trim()
$RlsEnabledCount = (& $PsqlExe -h $HostName -p $Port -U $User -d $Database -tAc "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relrowsecurity = true;").Trim()
$RlsForcedCount = (& $PsqlExe -h $HostName -p $Port -U $User -d $Database -tAc "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relforcerowsecurity = true;").Trim()
$RoleCheck = (& $PsqlExe -h $HostName -p $Port -U $User -d $Database -tAc "SELECT rolname || '|super=' || rolsuper || '|bypassrls=' || rolbypassrls || '|inherit=' || rolinherit || '|login=' || rolcanlogin FROM pg_roles WHERE rolname = 'campuscore_app';").Trim()

Write-Host "[db-reset] Verification Summary:"
Write-Host "  - Public tables:       $PublicTableCount"
Write-Host "  - RLS enabled tables:  $RlsEnabledCount"
Write-Host "  - RLS forced tables:   $RlsForcedCount"
Write-Host "  - App role status:     $RoleCheck"

if ($RoleCheck -notmatch "bypassrls=f" -or $RoleCheck -notmatch "super=f") {
    throw "Security check failed: campuscore_app must have rolsuper=f and rolbypassrls=f (got: $RoleCheck)"
}

Write-Host "[db-reset] Reset and verification completed successfully."
