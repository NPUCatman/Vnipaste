#Requires -Version 5.1
<#
Install Vnipaste for the current user (no administrator rights).

Usage:
  pwsh -File scripts\install.ps1
  pwsh -File scripts\install.ps1 -Autostart
  pwsh -File scripts\install.ps1 -NoLaunch
#>
[CmdletBinding()]
param(
    [switch]$Autostart,
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root 'dist\Vnipaste.exe'
if (-not (Test-Path $source)) {
    throw "dist\Vnipaste.exe not found. Run scripts\build.ps1 first."
}

$installDir = Join-Path $env:LOCALAPPDATA 'Programs\Vnipaste'
$target = Join-Path $installDir 'Vnipaste.exe'
New-Item -ItemType Directory -Force -Path $installDir | Out-Null

if (Test-Path $target) {
    try { & $target --quit | Out-Null } catch { }
    Start-Sleep -Milliseconds 500
}
Copy-Item -LiteralPath $source -Destination $target -Force

$shell = New-Object -ComObject WScript.Shell
function New-Shortcut([string]$Path) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    $lnk = $shell.CreateShortcut($Path)
    $lnk.TargetPath = $target
    $lnk.WorkingDirectory = $installDir
    $lnk.IconLocation = "$target,0"
    $lnk.Description = 'Vnipaste - F2 框选录屏'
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
    Write-Host 'Vnipaste is running in the system tray. Press F2 to record.'
}
