@echo off
rem ============================================================
rem  Alphadia Genesis - diagnostic launcher
rem  Runs the game windowed and writes a Unity log next to this
rem  file, so a crash / black screen can be traced afterwards.
rem  Pure ASCII on purpose: cmd.exe reads .bat with the OEM code
rem  page, non-ASCII bytes here would corrupt the paths.
rem ============================================================
setlocal
pushd "%~dp0"

set "GAME=%~dp0..\alphak.exe"
if not exist "%GAME%" set "GAME=%~dp0..\..\alphak.exe"
if not exist "%GAME%" goto NOEXE

echo.
echo  Launching with logging enabled...
echo  Log file: %~dp0game_log.txt
echo.
echo  Please walk to the weapon / armor shop, open its menu,
echo  wait for the black screen, then close the game.
echo.

if exist "%~dp0game_log.txt" del "%~dp0game_log.txt"
"%GAME%" -logFile "%~dp0game_log.txt" -screen-fullscreen 0 -screen-width 1280 -screen-height 720

echo.
echo  Game exited. Log written to:
echo  %~dp0game_log.txt
echo.
pause
exit /b 0

:NOEXE
echo.
echo [ERROR] alphak.exe was not found.
echo         Put this file inside the game folder (next to alphak.exe)
echo         or inside the _cn_patch folder of the game.
echo.
pause
exit /b 1
