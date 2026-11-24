@echo off
rem ============================================================
rem  Alphadia Genesis Chinese patch - uninstaller
rem  Pure ASCII on purpose; see install.bat for the reason.
rem ============================================================
setlocal
pushd "%~dp0"

if not exist ".\patch.ps1" goto NOPATCH

powershell -NoProfile -ExecutionPolicy Bypass -File ".\patch.ps1" -Mode uninstall
set "RC=%ERRORLEVEL%"
popd

if not "%RC%"=="0" goto FAILED
exit /b 0

:NOPATCH
echo.
echo [ERROR] patch.ps1 was not found next to this file.
echo.
pause
exit /b 1

:FAILED
echo.
echo [ERROR] Uninstall did not finish (exit code %RC%).
echo         You can also restore manually: rename the files
echo         resources.assets.orig       -^> resources.assets
echo         resources.assets.resS.orig  -^> resources.assets.resS
echo         inside the game's alphak_Data folder.
echo.
pause
exit /b %RC%
