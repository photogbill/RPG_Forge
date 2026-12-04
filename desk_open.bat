@echo off
rem BUILD 112 Part 3 - opens the DESK'S DOOR to the internet (a cloudflared quick tunnel: a new address every time).
rem Only the desk is behind it (its desk_* tools), never the forge's own connector. Close this window, or run
rem desk_close.bat, to shut it. After a restart it is shut until you run this again.
setlocal
cd /d "%~dp0"
title RPG Forge - the desk's door (OPEN while this window is open)
if not exist "venv_mcp\Scripts\python.exe" goto nomcp
set "CFDIR=engines\cloudflared\2026.11.2"
set "CF=%CFDIR%\cloudflared.exe"
set "CFSHA=555b46c85582461d189cac30d14ad05480d612613801be9f110b8ce08c5b2113"
if exist "%CF%" goto run
echo.
echo  cloudflared 2026.11.2 is not here yet: Cloudflare's tunnel program, licence Apache-2.0, about 55 MB,
echo  from github.com/cloudflare/cloudflared/releases. Its checksum is checked before it is used.
echo.
choice /c YN /m "Download it now"
if errorlevel 2 goto stop
if not exist "%CFDIR%" mkdir "%CFDIR%"
curl.exe -L --fail -o "%CF%.part" "https://github.com/cloudflare/cloudflared/releases/download/2026.11.2/cloudflared-windows-amd64.exe"
if errorlevel 1 goto dlfail
powershell -NoProfile -Command "if ((Get-FileHash '%CF%.part' -Algorithm SHA256).Hash -ne '%CFSHA%') { exit 1 }"
if errorlevel 1 goto badsum
move /y "%CF%.part" "%CF%" >nul
:run
venv_mcp\Scripts\python.exe -m forge.deskserver.door --open
echo.
echo  The desk's door is shut.
pause
exit /b 0
:nomcp
echo  venv_mcp is missing: run mcp_setup.bat once first.
pause
exit /b 1
:dlfail
echo  The download failed. Nothing was opened.
pause
exit /b 1
:badsum
echo  The download's checksum is wrong, so it was NOT used. It is kept as %CF%.part for a look.
pause
exit /b 1
:stop
echo  Nothing downloaded, nothing opened.
pause
exit /b 1
