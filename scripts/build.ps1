#Requires -Version 5.1
<#
Build a portable, single-file Vnipaste.exe.

Usage:
  pwsh -File scripts\build.ps1
  pwsh -File scripts\build.ps1 -SkipTests
#>
[CmdletBinding()]
param(
    [switch]$SkipTests
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Host 'Creating .venv ...'
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the virtual environment.' }
}

Write-Host 'Installing build dependencies ...'
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }

Write-Host 'Generating icon ...'
& $python scripts\make_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed.' }

if (-not $SkipTests) {
    Write-Host 'Running tests ...'
    $env:VNIPASTE_APP_DIR = Join-Path $root '.pytest-data\app'
    $env:VNIPASTE_LOCAL_DIR = Join-Path $root '.pytest-data\local'
    $env:VNIPASTE_SAVE_DIR = Join-Path $root '.pytest-data\save'
    & $python -m pytest
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed; refusing to build.' }
}

Write-Host 'Building dist\Vnipaste\Vnipaste.exe ...'
$pyinstaller = Join-Path $root '.venv\Scripts\pyinstaller.exe'
if (Test-Path (Join-Path $root 'dist\Vnipaste.exe')) {
    Remove-Item -LiteralPath (Join-Path $root 'dist\Vnipaste.exe') -Force
}
& $pyinstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --noupx `
    --name Vnipaste `
    --icon assets\vnipaste.ico `
    --version-file packaging\version_info.txt `
    --add-data "assets;assets" `
    --paths src `
    --hidden-import mss.windows `
    --distpath dist `
    --workpath build `
    packaging\entry.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }

$folder = Join-Path $root 'dist\Vnipaste'
$exe = Join-Path $folder 'Vnipaste.exe'
if (-not (Test-Path $exe)) { throw 'Build finished but dist\Vnipaste\Vnipaste.exe is missing.' }
$version = (Select-String -Path (Join-Path $root 'src\vnipaste\__init__.py') -Pattern '__version__ = "([^"]+)"').Matches.Groups[1].Value
$zip = Join-Path $root "dist\Vnipaste-$version-portable.zip"
if (Test-Path $zip) { Remove-Item -LiteralPath $zip -Force }
Compress-Archive -Path (Join-Path $folder '*') -DestinationPath $zip -CompressionLevel Optimal
$size = [math]::Round(((Get-ChildItem $folder -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
Write-Host "Built $exe (folder $size MB)"
Write-Host "Built $zip"
