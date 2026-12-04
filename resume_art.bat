@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Resume the art - RPG_Forge
rem BUILD 99: carry on after pause_art.bat. Starts art around the clock in its own window if it is not running.
rem You never edit this file.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m forge.art_pause resume %*
echo.
pause
