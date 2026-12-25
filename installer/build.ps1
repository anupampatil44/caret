# Builds dist\Caret-Setup-<version>.exe. Needs Python 3.11 or newer and Inno Setup 6.
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
function Run { & $args[0] $args[1..$args.Count]; if ($LASTEXITCODE) { throw "$($args[0]) failed ($LASTEXITCODE)" } }

# A clean environment, so nothing else installed on this PC ends up in the app.
$python = "build\venv\Scripts\python.exe"
if (-not (Test-Path $python)) { Run python -m venv build\venv }
Run $python -m pip install --quiet --disable-pip-version-check ".[dev]"

Run $python -m PyInstaller --noconfirm --clean --log-level WARN --windowed --name Caret --icon "$PWD\src\caret\web\caret.ico" `
    --paths src --add-data "$PWD\src\caret\web;caret\web" --collect-all uiautomation --collect-all sherpa_onnx --hidden-import comtypes.stream `
    --exclude-module PIL --exclude-module pytest --exclude-module tkinter --specpath build src\caret\__main__.py

$check = Start-Process dist\Caret\Caret.exe --check -Wait -PassThru
if ($check.ExitCode) { throw "The packaged app didn't start ($($check.ExitCode))" }

$iscc = @((Get-Command iscc -ErrorAction SilentlyContinue).Source, "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 is missing. Install it with: winget install JRSoftware.InnoSetup" }
$version = & $python -c "import caret; print(caret.__version__)"
Run $iscc /Qp "/DVersion=$version" installer\caret.iss
Get-Item "dist\Caret-Setup-$version.exe" | Select-Object FullName, Length
