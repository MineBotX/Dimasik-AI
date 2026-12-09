@echo off
setlocal
title Восстановление модели речи Димасика
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-vosk-model.ps1"
if errorlevel 1 (
  echo.
  echo Не удалось восстановить модель речи. Проверь интернет и попробуй снова.
  pause
) else (
  echo.
  echo Готово. Перезапусти Димасика.
  pause
)
