$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw 'Could not create virtual environment.' }
}
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $projectPython -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
& $projectPython -m pip install --no-deps -e .
if ($LASTEXITCODE) { throw 'Local package installation failed.' }
& $projectPython scripts/setup.py
docker compose up -d --wait
if ($LASTEXITCODE) { throw 'Start Docker Desktop and retry. Existing data is retained.' }
& $projectPython -m harness.cli init-db
if ($LASTEXITCODE) { throw 'Database schema setup failed.' }
& $projectPython -m harness.cli check
if ($LASTEXITCODE) { throw 'Database connection check failed.' }
& $projectPython -m harness.cli demo
if ($LASTEXITCODE) { throw 'Fake demo failed.' }
Write-Host 'Ready. Run .\start.ps1. No real model calls were made.'

