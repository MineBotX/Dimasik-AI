@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Dimasik - автоматическая установка Python и PyTorch

echo ==========================================
echo   Dimasik - установка Python и PyTorch
echo ==========================================
echo.

cd /d "%~dp0"

echo [1/4] Проверка Python 3.12...
py -3.12 --version >nul 2>nul
if not errorlevel 1 goto :python_ready

echo Python 3.12 не найден. Начинаю автоматическую установку...

where winget >nul 2>nul
if not errorlevel 1 (
    echo Установка через Windows Package Manager...
    winget install --id Python.Python.3.12 --exact --scope user --silent --accept-package-agreements --accept-source-agreements
)

py -3.12 --version >nul 2>nul
if not errorlevel 1 goto :python_ready

echo.
echo Установка через официальный установщик python.org...
set "INSTALLER=%TEMP%\python-3.12.10-amd64.exe"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile '%INSTALLER%'"
if errorlevel 1 (
    echo [ОШИБКА] Не удалось скачать Python. Проверь подключение к интернету.
    goto :failed
)

start /wait "" "%INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_pip=1 Include_test=0
if errorlevel 1 (
    echo [ОШИБКА] Установщик Python завершился с ошибкой.
    goto :failed
)

del "%INSTALLER%" >nul 2>nul

py -3.12 --version >nul 2>nul
if not errorlevel 1 goto :python_ready

set "PYTHON=%LocalAppData%\Programs\Python\Python312\python.exe"
if exist "%PYTHON%" goto :python_ready_direct

echo [ОШИБКА] Python установщик завершился, но Python не найден.
goto :failed

:python_ready
set "PYTHON=py -3.12"
goto :install_packages

:python_ready_direct
echo Python найден: %PYTHON%

:install_packages
echo.
%PYTHON% --version
if errorlevel 1 goto :failed

echo.
echo [2/4] Обновление pip...
%PYTHON% -m ensurepip --upgrade
if errorlevel 1 goto :failed
%PYTHON% -m pip install --upgrade pip
if errorlevel 1 goto :failed

echo.
echo [3/4] Установка библиотек проекта...
if exist requirements.txt (
    %PYTHON% -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
) else (
    echo [ПРЕДУПРЕЖДЕНИЕ] requirements.txt не найден. Пропускаю.
)

echo.
echo [4/4] Установка PyTorch для CPU...
%PYTHON% -m pip install torch --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto :failed

echo.
echo Проверка PyTorch...
%PYTHON% -c "import torch; print('PyTorch:', torch.__version__); print('CUDA доступна:', torch.cuda.is_available()); print('Устройство: CPU')"
if errorlevel 1 goto :failed

echo.
echo ==========================================
echo   ГОТОВО! Python, библиотеки и PyTorch установлены.
echo   Перезапусти Димасика и выбери DimaCore Transformer.
echo ==========================================
pause
exit /b 0

:failed
echo.
echo [ОШИБКА] Установка не завершена.
echo Проверь интернет, свободное место и права текущего пользователя.
echo Можно повторно запустить этот BAT-файл после устранения проблемы.
pause
exit /b 1
