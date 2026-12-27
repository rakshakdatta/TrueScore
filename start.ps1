$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) { throw 'Run .\setup.ps1 first.' }
docker compose up -d --wait
if ($LASTEXITCODE) { throw 'Docker database is not ready.' }
function Test-LocalListener([int] $Port) {
    $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    return @($listeners | Where-Object { $_.Port -eq $Port }).Count -gt 0
}
function Test-TrueScoreApi {
    try {
        $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8010/health' -TimeoutSec 2
        $schema = Invoke-RestMethod -Uri 'http://127.0.0.1:8010/openapi.json' -TimeoutSec 2
        return $health.status -eq 'ok' -and $schema.info.title -eq 'TrueScore'
    } catch { return $false }
}
function Test-StreamlitHealth {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8502/_stcore/health' -TimeoutSec 2
        return $response.StatusCode -eq 200 -and $response.Content.Trim() -eq 'ok'
    } catch { return $false }
}
$backendAlreadyRunning = Test-LocalListener 8010
$dashboardAlreadyRunning = Test-LocalListener 8502
if ($backendAlreadyRunning -and -not (Test-TrueScoreApi)) {
    throw 'Port 8010 is occupied, but it did not respond as a healthy TrueScore API. No process was stopped.'
}
if ($dashboardAlreadyRunning) {
    if ($backendAlreadyRunning -and (Test-StreamlitHealth)) {
        Write-Host 'TrueScore is already running. No second copy was started.'
        Write-Host 'Dashboard: http://127.0.0.1:8502 | API docs: http://127.0.0.1:8010/docs'
        return
    }
    throw 'Port 8502 is occupied and the existing TrueScore pair could not be verified. No process was stopped.'
}
$backendProcess = $null
try {
    New-Item -ItemType Directory -Path '.local' -Force | Out-Null
    if (-not $backendAlreadyRunning) {
        $backendProcess = Start-Process -FilePath $projectPython -ArgumentList @('-m','uvicorn','harness.api:app','--host','127.0.0.1','--port','8010') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.local\api.log' -RedirectStandardError '.local\api-errors.log'
        $startupDeadline = (Get-Date).AddSeconds(25)
        while (-not (Test-TrueScoreApi)) {
            if ($backendProcess.HasExited -or (Get-Date) -gt $startupDeadline) {
                throw 'The API did not become ready. Check .local\api-errors.log.'
            }
            Start-Sleep -Milliseconds 300
        }
    } else {
        Write-Host 'Reusing the healthy TrueScore API already running on port 8010.'
    }
    Write-Host 'TrueScore: http://127.0.0.1:8502 | API docs: http://127.0.0.1:8010/docs'
    Write-Host 'Ctrl+C stops processes started by this launcher. Database data remains in its Docker volume.'
    & $projectPython -m streamlit run app/report.py --server.address 127.0.0.1 --server.port 8502 --server.headless true --browser.gatherUsageStats false
} finally {
    if ($backendProcess -and -not $backendProcess.HasExited) { Stop-Process -Id $backendProcess.Id }
}

