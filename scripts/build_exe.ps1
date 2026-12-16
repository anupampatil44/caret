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
Write-Host "Built dist\Caret\Caret.exe"
