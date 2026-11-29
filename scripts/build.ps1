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

Write-Host 'Building dist\Vnipaste.exe ...'
$pyinstaller = Join-Path $root '.venv\Scripts\pyinstaller.exe'
& $pyinstaller `
    --noconfirm `
    --clean `
    --onefile `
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

$exe = Join-Path $root 'dist\Vnipaste.exe'
if (-not (Test-Path $exe)) { throw 'Build finished but dist\Vnipaste.exe is missing.' }
$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "Built $exe ($size MB)"
