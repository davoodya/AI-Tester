param(
    [string]$Python = ".venv\\Scripts\\python.exe"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectRoot

if (-not (Test-Path $Python)) {
    throw "Project virtualenv not found: $Python"
}

& $Python -m pip install -r requirements.txt -r requirements-gui.txt -r requirements-build.txt
if (-not (Test-Path "icon\\brain.ico")) {
    throw "Windows icon asset not found: icon\\brain.ico"
}
& $Python -m PyInstaller --clean --noconfirm ai-tester.spec

Write-Host "Built artifacts:"
Get-ChildItem -Path (Join-Path $projectRoot "dist") -Filter "*.exe" | Select-Object Name, Length
Write-Host "Copy the dist directory to the target Windows machine."
