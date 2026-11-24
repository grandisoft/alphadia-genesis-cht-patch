@echo off
rem ============================================================
rem  Alphadia Genesis Chinese patch - installer
rem  This .bat is intentionally pure ASCII: cmd.exe reads .bat files
rem  using the OEM code page, so any non-ASCII byte here would break
rem  paths and prompts. All Chinese messages live in patch.ps1,
rem  which is saved as UTF-8 with BOM and rendered by PowerShell.
rem ============================================================
setlocal
pushd "%~dp0"

if not exist ".\patch.ps1" goto NOPATCH
if not exist ".\payload\resources.assets" goto NOPAYLOAD

powershell -NoProfile -ExecutionPolicy Bypass -File ".\patch.ps1" -Mode install
set "RC=%ERRORLEVEL%"
popd

if not "%RC%"=="0" goto FAILED
exit /b 0

:NOPATCH
echo.
echo [ERROR] patch.ps1 was not found next to this file.
echo         Please keep all files of this folder together.
echo.
pause
exit /b 1

:NOPAYLOAD
echo.
echo [ERROR] payload folder is missing or incomplete.
echo         Expected: payload\resources.assets and resources.assets.resS
echo.
pause
exit /b 1

:FAILED
echo.
echo [ERROR] The installer did not finish (exit code %RC%).
echo         If Windows blocked the PowerShell script, copy the two files
echo         inside the "payload" folder over the same-named files in the
echo         game's alphak_Data folder manually.
echo.
pause
exit /b %RC%
