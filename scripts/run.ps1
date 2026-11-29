#Requires -Version 5.1
<# Create the virtual environment (if needed) and run Vnipaste from source. #>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    python -m venv .venv
    & $python -m pip install --quiet -r requirements.txt
}
& $python Vnipaste.pyw @args
