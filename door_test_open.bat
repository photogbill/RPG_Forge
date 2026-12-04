@echo off
rem BUILD 112 Part 0 - the THROWAWAY desk door test. Opens a public test address to a 4-tool test server.
rem Close this window to shut it. Nothing here reads the forge or a game; the tools touch local\desk_door_test only.
setlocal
cd /d "%~dp0"
title RPG Forge - desk door test (throwaway) - close this window to shut the door
if not exist "venv_mcp\Scripts\python.exe" goto nomcp
set "CFDIR=engines\cloudflared\2026.11.2"
set "CF=%CFDIR%\cloudflared.exe"
set "CFSHA=555b46c85582461d189cac30d14ad05480d612613801be9f110b8ce08c5b2113"
if exist "%CF%" goto run
echo.
echo  cloudflared 2026.11.2 is not here yet. It is Cloudflare's tunnel program:
echo  licence Apache-2.0, about 55 MB, from github.com/cloudflare/cloudflared/releases
echo  It goes into D:\RPG_Forge\%CFDIR% and its checksum is checked before it is used.
echo.
choice /c YN /m "Download it now"
if errorlevel 2 goto stop
if not exist "%CFDIR%" mkdir "%CFDIR%"
curl.exe -L --fail -o "%CF%.part" "https://github.com/cloudflare/cloudflared/releases/download/2026.11.2/cloudflared-windows-amd64.exe"
if errorlevel 1 goto dlfail
powershell -NoProfile -Command "if ((Get-FileHash '%CF%.part' -Algorithm SHA256).Hash -ne '%CFSHA%') { exit 1 }"
if errorlevel 1 goto badsum
move /y "%CF%.part" "%CF%" >nul
echo  cloudflared checked and in place.
:run
venv_mcp\Scripts\python.exe -m forge.deskserver.door_test --tunnel
echo.
echo  The door is shut.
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
