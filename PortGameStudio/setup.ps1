$ErrorActionPreference = 'Stop'
$studioRoot = Split-Path -Parent $PSScriptRoot
$studioEnv = Join-Path $studioRoot 'Workspace\port-game-studio-env'
if (-not (Test-Path -LiteralPath (Join-Path $studioEnv 'Scripts\python.exe'))) {
    python -m venv $studioEnv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python environment' }
}
& (Join-Path $studioEnv 'Scripts\python.exe') -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install UI dependencies' }
Write-Output 'Ready. Open run.cmd to launch Port Game Studio.'
