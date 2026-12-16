$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}
& $python -m PyInstaller --noconfirm --clean --windowed --name Caret --paths src `
    --hidden-import uiautomation `
    --hidden-import dotenv `
    --hidden-import google.genai `
    --hidden-import openai `
    --hidden-import anthropic `
    --hidden-import webview `
    --hidden-import sherpa_onnx `
    --hidden-import clr_loader `
    --add-data "src/harness/web;harness/web" `
    src/harness/app.py
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE. dist\Caret was not replaced."
}
$html = Join-Path (Get-Location) "dist\Caret\_internal\harness\web\index.html"
$built = Get-Content $html -Raw
if ($built -notmatch "Ask Caret") {
    throw "The new window was not packaged. dist\Caret still has the old screen."
}
Write-Host "Built dist\Caret\Caret.exe"
