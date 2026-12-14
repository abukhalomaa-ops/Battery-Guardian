@echo off
setlocal
title Building Battery Guardian Installer...
cd /d "%~dp0"

echo ========================================================
echo  Building Battery Guardian Setup (Inno Setup)
echo ========================================================
echo.

rem --- 1) Locate the Inno Setup 6 command line compiler ---
set "ISCC="
where iscc >nul 2>nul && set "ISCC=iscc"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if not defined ISCC (
    echo [ERROR] Inno Setup 6 was not found on this machine.
    echo         Download and install it from: https://jrsoftware.org/isdl.php
    echo.
    pause
    exit /b 1
)

rem --- 2) The installer needs the PyInstaller output ---
if not exist "dist\BatteryGuardian\BatteryGuardian.exe" (
    echo [ERROR] dist\BatteryGuardian\BatteryGuardian.exe was not found.
    echo         Run build.bat first to create the executable, then try again.
    echo.
    pause
    exit /b 1
)

echo Using compiler: %ISCC%
echo Compiling:      BatteryGuardian.iss
echo.

rem --- 3) Compile ---
"%ISCC%" "BatteryGuardian.iss"
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] Installer build failed with code %EXIT_CODE%.
    echo         Scroll up to see the compiler output above.
    echo.
    pause
    exit /b %EXIT_CODE%
)

echo.
echo [SUCCESS] Installer created in the "Output" folder:
dir /b "Output\*.exe" 2>nul
echo.
pause
endlocal
