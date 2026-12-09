@echo off
title DimaCore 3.0 Console
cd /d "%~dp0"
py -3 -m assistant.dimacore_cli %*
if errorlevel 1 (
  echo.
  echo Не удалось запустить DimaCore. Проверь Python и зависимости.
  pause
)
