param(
    [string]$Python = 'C:\Port_Game\Workspace\port-game-studio-env\Scripts\python.exe',
    [string]$DistPath = '',
    [string]$Version = '0.3.2',
    [switch]$PackageZip
)
$ErrorActionPreference = 'Stop'
$appRoot = $PSScriptRoot
$workspaceRoot = Split-Path -Parent $appRoot
$buildRoot = Join-Path $workspaceRoot 'Workspace\AndroidPortStudio-Build'
$distRoot = if ($DistPath) { $DistPath } else { Join-Path $workspaceRoot "Releases\AndroidPortStudio\v$Version" }
& $Python -m PyInstaller --noconfirm --onedir --windowed --name AndroidPortStudio `
    --manifest (Join-Path $appRoot 'windows.manifest') --paths $appRoot `
    --distpath $distRoot --workpath (Join-Path $buildRoot 'work') --specpath $buildRoot `
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtTest `
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets `
    (Join-Path $appRoot 'main.py')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
$dest = Join-Path $distRoot 'AndroidPortStudio'
Copy-Item -LiteralPath (Join-Path $appRoot 'runtime'),(Join-Path $appRoot 'assets'),(Join-Path $appRoot 'LICENSES'),(Join-Path $appRoot 'tools') -Destination $dest -Recurse -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'metadata_inspect.py') -Destination $dest -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'engine_compat.py') -Destination $dest -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'peanuts_bridge.py'),(Join-Path $appRoot 'backend.py') -Destination $dest -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'peanuts_pc.py') -Destination $dest -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'peanuts_handoff.py') -Destination $dest -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'peanuts_export.py') -Destination $dest -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'engine_entry.py'),(Join-Path $appRoot 'README-TH.txt'),(Join-Path $appRoot 'THIRD-PARTY-NOTICES.txt'),(Join-Path $appRoot 'Verification.txt') -Destination $dest -Force
$sourceDest = Join-Path $dest 'Source'
New-Item -ItemType Directory -Force -Path $sourceDest | Out-Null
Get-ChildItem -LiteralPath $appRoot -File | Where-Object { $_.Extension -in '.py','.ps1','.manifest','.txt' } | Copy-Item -Destination $sourceDest -Force
Copy-Item -LiteralPath (Join-Path $appRoot 'tests') -Destination $sourceDest -Recurse -Force
Write-Output (Join-Path $dest 'AndroidPortStudio.exe')
if ($PackageZip) {
    $releaseDir = Split-Path -Parent $distRoot
    New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null
    $zipName = "AndroidPortStudio-$Version-Windows-x64.zip"
    $zipPath = Join-Path $releaseDir $zipName
    Compress-Archive -Path $dest -DestinationPath $zipPath -Force
    $hash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -LiteralPath "$zipPath.sha256" -Value "$hash  $zipName" -Encoding ascii
    Write-Output "Packaged: $zipPath"
}
