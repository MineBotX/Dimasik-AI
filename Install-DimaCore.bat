@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Dimasik - установка Python и PyTorch

echo ==========================================
echo   Dimasik - установка компонентов DimaCore
echo ==========================================
echo.

set "ROOT=%~dp0"
cd /d "%ROOT%"

where winget >nul 2>nul
if errorlevel 1 (
    echo [ОШИБКА] Не найден winget.
    echo Установи App Installer из Microsoft Store и запусти файл снова.
    echo Либо установи Python 3.12 вручную: https://www.python.org/downloads/release/python-31210/
    pause
    exit /b 1
)

echo [1/4] Проверка Python 3.12...
py -3.12 --version >nul 2>nul
if errorlevel 1 (
    echo Python 3.12 не найден. Устанавливаю...
    winget install --id Python.Python.3.12 --exact --scope user --silent --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [ОШИБКА] Не удалось установить Python через winget.
        echo Установи Python 3.12 вручную с https://www.python.org/downloads/
        pause
        exit /b 1
    )
)

set "PYTHON=py -3.12"
%PYTHON% --version
if errorlevel 1 (
    echo [ОШИБКА] Python 3.12 установлен, но не найден через launcher.
    echo Перезапусти терминал или установи Python 3.12 с python.org, включив Python Launcher.
    pause
    exit /b 1
)

echo.
echo [2/4] Обновление pip...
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
echo Проверь подключение к интернету и свободное место на диске.
echo Для диагностики запусти команды вручную:
echo   py -3.12 -m pip install -r requirements.txt
echo   py -3.12 -m pip install torch --index-url https://download.pytorch.org/whl/cpu
pause
exit /b 1
