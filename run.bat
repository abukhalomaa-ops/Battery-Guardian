@echo off
setlocal
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
title Battery Guardian
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo [ERROR] Python is not installed or not available in PATH.
    echo         Install Python 3 and make sure "python" works in a new Command Prompt.
    echo.
    pause
    exit /b 1
)

echo Starting Battery Guardian...
echo.
python "%~dp0main.py"
set EXIT_CODE=%ERRORLEVEL%

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] Battery Guardian exited with code %EXIT_CODE%.
    echo         Scroll up to see the error details above.
    echo.
    pause
    exit /b %EXIT_CODE%
)

echo.
echo Battery Guardian has closed.
echo If it was already running, its window was brought to the front instead.
echo Use the tray menu "Exit Application" to quit it completely.
endlocal

