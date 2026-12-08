[CmdletBinding()]
param(
    [switch]$WithE2E
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$TotalSteps = if ($WithE2E) { 6 } else { 4 }

Push-Location $RepoRoot
try {
    Write-Host "[verify-all] [1/$TotalSteps] Resetting local PostgreSQL 17.4 database and verifying RLS ..."
    powershell -ExecutionPolicy Bypass -File (Join-Path $RepoRoot "scripts\db-reset.ps1")
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    Write-Host "[verify-all] [2/$TotalSteps] Running backend Pytest suite ..."
    Push-Location (Join-Path $RepoRoot "backend")
    try {
        $VenvPython = ".\.venv\Scripts\python.exe"
        if (-not (Test-Path $VenvPython)) {
            throw "Backend virtual environment Python not found at backend\.venv\Scripts\python.exe"
        }
        & $VenvPython -m pytest -v
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    } finally {
        Pop-Location
    }

    Write-Host "[verify-all] [3/$TotalSteps] Running frontend lint and production build ..."
    Push-Location (Join-Path $RepoRoot "frontend")
    try {
        npm run lint
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
        npm run build
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    } finally {
        Pop-Location
    }

    Write-Host "[verify-all] [4/$TotalSteps] Running frontend secret-hygiene check ..."
    $FrontendDir = Join-Path $RepoRoot "frontend"
    $FrontendSrcDir = Join-Path $FrontendDir "src"
    $EnvFiles = @(Get-ChildItem -Path $FrontendDir -Filter ".env*" -File -Force -ErrorAction SilentlyContinue)
    $SrcFiles = @(Get-ChildItem -Path $FrontendSrcDir -Recurse -File -Force -ErrorAction SilentlyContinue)
    $ScanTargets = @($EnvFiles) + @($SrcFiles)

    if ($ScanTargets.Count -gt 0) {
        $SecretPattern = "SERVICE_ROLE|JWT_SECRET|POSTGRES_PASSWORD|DATABASE_URL"
        $SecretHits = @($ScanTargets | Select-String -Pattern $SecretPattern)
        if ($SecretHits.Count -gt 0) {
            Write-Host "[verify-all] ERROR: Sensitive server-only secret pattern found in frontend files:" -ForegroundColor Red
            foreach ($Hit in $SecretHits) {
                Write-Host "  $($Hit.Path):$($Hit.LineNumber): $($Hit.Line.Trim())" -ForegroundColor Red
            }
            exit 1
        }
    }
    Write-Host "[verify-all] Secret-hygiene check passed ($($ScanTargets.Count) files scanned)."

    if ($WithE2E) {
        Write-Host "[verify-all] [5/$TotalSteps] Resetting database to clean seeded state before E2E ..."
        powershell -ExecutionPolicy Bypass -File (Join-Path $RepoRoot "scripts\db-reset.ps1")
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }

        Write-Host "[verify-all] [6/$TotalSteps] Running Playwright browser E2E suite ..."
        Push-Location (Join-Path $RepoRoot "frontend")
        try {
            npx playwright test
            if ($LASTEXITCODE -ne 0) {
                exit $LASTEXITCODE
            }
        } finally {
            Pop-Location
        }
    }

    Write-Host "[verify-all] All verification steps completed successfully."
} finally {
    Pop-Location
}
