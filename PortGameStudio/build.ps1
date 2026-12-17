param([string]$DistPath = '', [switch]$PackageZip)
$ErrorActionPreference = 'Stop'
$studioRoot = Split-Path -Parent $PSScriptRoot
$initText = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'studio\__init__.py')
$version = if ($initText -match 'VERSION\s*=\s*["'']([^"'']+)["'']') { $Matches[1] } else { 'dev' }
$studioPython = Join-Path $studioRoot 'Workspace\port-game-studio-env\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $studioPython)) { throw 'Run setup.ps1 first' }
& $studioPython -m pip install pyinstaller==6.22.3
if ($LASTEXITCODE -ne 0) { throw 'Could not install PyInstaller' }
$studioWork = Join-Path $studioRoot 'Workspace\PortGameStudio-Build'
if (-not $DistPath) { $DistPath = Join-Path $studioRoot "Releases\PortGameStudio\v$version" }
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
$desktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Port Game Studio.lnk'
if (Test-Path -LiteralPath $desktopLnk) {
    $shell = New-Object -ComObject WScript.Shell
    $sc = $shell.CreateShortcut($desktopLnk)
    $sc.TargetPath = "$studioDist\PortGameStudio.exe"
    $sc.WorkingDirectory = $studioDist
    $sc.IconLocation = "$studioDist\PortGameStudio.exe,0"
    $sc.Save()
    Write-Output "Updated shortcut: $desktopLnk -> $studioDist\PortGameStudio.exe"
}
if ($PackageZip) {
    $releaseDir = Split-Path -Parent $DistPath
    New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null
    $zipName = "PortGameStudio-$version-Windows-x64.zip"
    $zipPath = Join-Path $releaseDir $zipName
    Compress-Archive -Path $studioDist -DestinationPath $zipPath -Force
    $hash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -LiteralPath "$zipPath.sha256" -Value "$hash  $zipName" -Encoding ascii
    Write-Output "Packaged: $zipPath"
}
