param([string]$DistPath = '')
$ErrorActionPreference = 'Stop'
$studioRoot = Split-Path -Parent $PSScriptRoot
$studioPython = Join-Path $studioRoot 'Workspace\port-game-studio-env\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $studioPython)) { throw 'Run setup.ps1 first' }
& $studioPython -m pip install pyinstaller==6.22.3
if ($LASTEXITCODE -ne 0) { throw 'Could not install PyInstaller' }
$studioWork = Join-Path $studioRoot 'Workspace\PortGameStudio-Build'
if (-not $DistPath) { $DistPath = Join-Path $PSScriptRoot 'dist' }
New-Item -ItemType Directory -Force -Path $studioWork | Out-Null
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = $PSScriptRoot
& $studioPython (Join-Path $PSScriptRoot 'tools\make_icon.py') (Join-Path $studioWork 'studio.ico')
if ($LASTEXITCODE -ne 0) { throw 'Could not create icon' }
Remove-Item Env:QT_QPA_PLATFORM
& $studioPython -m PyInstaller --noconfirm --onedir --windowed --name PortGameStudio `
    --manifest (Join-Path $PSScriptRoot 'windows.manifest') `
    --paths $PSScriptRoot --icon (Join-Path $studioWork 'studio.ico') `
    --distpath $DistPath --workpath (Join-Path $studioWork 'work') `
    --specpath $studioWork --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtTest `
    (Join-Path $PSScriptRoot 'main.py')
if ($LASTEXITCODE -ne 0) { throw 'Could not build application' }
$studioDist = Join-Path $DistPath 'PortGameStudio'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'README-TH.txt'),(Join-Path $PSScriptRoot 'THIRD-PARTY-NOTICES.txt') -Destination $studioDist -Force
& $studioPython (Join-Path $PSScriptRoot 'tools\bundle_source.py') $studioDist
if ($LASTEXITCODE -ne 0) { throw 'Could not bundle source/notices' }
Write-Output "Built: $studioDist\PortGameStudio.exe"
