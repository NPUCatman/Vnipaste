#Requires -Version 5.1
<#
Install Vnipaste for the current user (no administrator rights).
The app is a portable folder: Vnipaste.exe plus its _internal folder.

Usage:
  powershell -ExecutionPolicy Bypass -File scripts\install.ps1
  powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Autostart
  powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -NoLaunch
#>
[CmdletBinding()]
param(
    [switch]$Autostart,
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$sourceDir = Join-Path $root 'dist\Vnipaste'
$sourceExe = Join-Path $sourceDir 'Vnipaste.exe'
if (-not (Test-Path $sourceExe)) {
    throw "dist\Vnipaste\Vnipaste.exe not found. Run scripts\build.ps1 first."
}

$installDir = Join-Path $env:LOCALAPPDATA 'Programs\Vnipaste'
$target = Join-Path $installDir 'Vnipaste.exe'

if (Test-Path $target) {
    try { & $target --quit | Out-Null } catch { }
    Start-Sleep -Milliseconds 700
}
if (Test-Path $installDir) {
    Remove-Item -LiteralPath $installDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $installDir | Out-Null
Copy-Item -Path (Join-Path $sourceDir '*') -Destination $installDir -Recurse -Force

$shell = New-Object -ComObject WScript.Shell
function New-Shortcut([string]$Path) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    $lnk = $shell.CreateShortcut($Path)
    $lnk.TargetPath = $target
    $lnk.WorkingDirectory = $installDir
    $lnk.IconLocation = "$target,0"
    $lnk.Description = 'Vnipaste - F1 截图 / F2 MP4 / F3 GIF'
    $lnk.Save()
}

$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Vnipaste.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Vnipaste.lnk'
New-Shortcut $startMenu
New-Shortcut $desktop

$startup = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\Vnipaste.lnk'
if ($Autostart) {
    New-Shortcut $startup
} elseif (Test-Path $startup) {
    Write-Host 'A startup shortcut already exists; leaving it enabled.'
}

Write-Host "Installed to $target"
Write-Host 'Start Menu and Desktop shortcuts were created.'
if (-not $NoLaunch) {
    Start-Process -FilePath $target -WorkingDirectory $installDir
    Write-Host 'Vnipaste is running in the system tray. Press F1 / F2 / F3 to start.'
}
