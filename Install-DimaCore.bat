@echo off
setlocal EnableExtensions
title Dimasik - Python and PyTorch setup
cd /d "%~dp0"
set "LOG=%TEMP%\Dimasik-PyTorch-Setup.log"
echo Dimasik Python and PyTorch setup
echo Log: "%LOG%"
echo.

> "%LOG%" echo Dimasik setup started

rem Find Python 3.12 first.
py -3.12 --version >>"%LOG%" 2>&1
if not errorlevel 1 goto PYTHON_LAUNCHER

echo Python 3.12 not found. Trying winget...
where winget >nul 2>&1
if not errorlevel 1 (
    winget install --id Python.Python.3.12 --exact --scope user --silent --accept-package-agreements --accept-source-agreements >>"%LOG%" 2>&1
)

py -3.12 --version >>"%LOG%" 2>&1
if not errorlevel 1 goto PYTHON_LAUNCHER

echo Trying official Python installer...
set "INSTALLER=%TEMP%\python-3.12.10-amd64.exe"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile $env:TEMP\python-3.12.10-amd64.exe" >>"%LOG%" 2>&1
if errorlevel 1 goto FAILED

if not exist "%INSTALLER%" goto FAILED
start /wait "" "%INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_pip=1 Include_test=0 >>"%LOG%" 2>&1
del "%INSTALLER%" >nul 2>&1

py -3.12 --version >>"%LOG%" 2>&1
if not errorlevel 1 goto PYTHON_LAUNCHER

set "PYTHON=%LocalAppData%\Programs\Python\Python312\python.exe"
if exist "%PYTHON%" goto PYTHON_DIRECT

echo ERROR: Python installation could not be verified.
goto FAILED

:PYTHON_LAUNCHER
set "PYTHON=py -3.12"
goto INSTALL

:PYTHON_DIRECT
echo Using "%PYTHON%"

:INSTALL
echo.
echo [1/3] Checking Python...
%PYTHON% --version
if errorlevel 1 goto FAILED

echo.
echo [2/3] Upgrading pip...
%PYTHON% -m ensurepip --upgrade >>"%LOG%" 2>&1
if errorlevel 1 goto FAILED
%PYTHON% -m pip install --upgrade pip >>"%LOG%" 2>&1
if errorlevel 1 goto FAILED

echo.
echo [3/3] Installing PyTorch CPU...
%PYTHON% -m pip install torch --index-url https://download.pytorch.org/whl/cpu >>"%LOG%" 2>&1
if errorlevel 1 goto FAILED

echo.
echo Verifying PyTorch...
%PYTHON% -c "import torch; print('PyTorch:', torch.__version__); print('CUDA available:', torch.cuda.is_available())"
if errorlevel 1 goto FAILED

echo.
echo SUCCESS: Python 3.12 and PyTorch are installed.
echo Restart Dimasik and try DimaCore Transformer again.
echo Full log: "%LOG%"
pause
exit /b 0

:FAILED
echo.
echo SETUP FAILED. See the log for details:
echo "%LOG%"
echo You can send this log file for troubleshooting.
pause
exit /b 1
