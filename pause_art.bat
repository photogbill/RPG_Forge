@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Pause the art - RPG_Forge
rem BUILD 99: pause the art so you can use the graphics card (a game). The thing in hand is finished first, then the card
rem is freed (ComfyUI puts its models away). "pause_art.bat now" parks the thing in hand at once instead (no try spent).
rem Art around the clock waits while paused; resume_art.bat carries on where it left off. You never edit this file.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m forge.art_pause pause %*
echo.
pause
