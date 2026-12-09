$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Fail($Text) { Write-Host ""; Write-Host "ERROR: $Text" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }

Write-Host "== Checking Python 3.12 ==" -ForegroundColor Cyan
$Python = $null
if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    & py -3.12 --version *> $null
    if ($LASTEXITCODE -eq 0) { $Python = "launcher" }
}
if (-not $Python) {
    $PythonExe = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    if (Test-Path $PythonExe) { $Python = $PythonExe }
}
if (-not $Python) {
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) { Fail "Python 3.12 is missing and winget is unavailable. Install Python 3.12 from python.org." }
    & winget install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { Fail "Python installation failed. Install Python 3.12 manually and retry." }
    $env:Path = "$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts;$env:Path"
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        & py -3.12 --version *> $null
        if ($LASTEXITCODE -eq 0) { $Python = "launcher" }
    }
    if (-not $Python) {
        $PythonExe = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
        if (Test-Path $PythonExe) { $Python = $PythonExe }
    }
}
if (-not $Python) { Fail "Python was installed but could not be found. Restart Windows and run setup again." }

Write-Host "== Creating virtual environment ==" -ForegroundColor Cyan
if (-not (Test-Path (Join-Path $Root ".venv\Scripts\python.exe"))) {
    if ($Python -eq "launcher") { & py -3.12 -m venv .venv } else { & $Python -m venv .venv }
    if ($LASTEXITCODE -ne 0) { Fail "Could not create Python virtual environment." }
}
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"

Write-Host "== Installing Python packages ==" -ForegroundColor Cyan
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail "pip upgrade failed." }
& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "Python packages installation failed." }

Write-Host "== Проверка русской модели речи ==" -ForegroundColor Cyan
& (Join-Path $Root "install-vosk-model.ps1")
if ($LASTEXITCODE -ne 0) { Fail "Не удалось установить модель распознавания речи." }
Write-Host "== Обучение собственного ядра Димасика ==" -ForegroundColor Cyan
& $VenvPython (Join-Path $Root "train_brain.py")
if ($LASTEXITCODE -ne 0) { Fail "Не удалось обучить собственное ядро." }

Write-Host "== Creating desktop shortcut ==" -ForegroundColor Cyan
$Shell = New-Object -ComObject WScript.Shell
$Desktop = [Environment]::GetFolderPath("Desktop")
$Shortcut = $Shell.CreateShortcut((Join-Path $Desktop "Димасик.lnk"))
$Shortcut.TargetPath = $VenvPython
$Shortcut.Arguments = '"' + (Join-Path $Root "assistant\main.py") + '"'
$Shortcut.WorkingDirectory = $Root
$Shortcut.Save()
Write-Host "Установка завершена. Запусти Димасика с рабочего стола." -ForegroundColor Green
Read-Host "Нажми Enter для закрытия"
exit 0
