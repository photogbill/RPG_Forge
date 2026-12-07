@echo off
chcp 65001 >nul
setlocal
REM BUILD 134: build the structure of every place in the game's register in Blender, one after another, on the
REM processor, all night. Needs no chat open. Run it again at any time: it carries on where it stopped, skips what
REM failed, and if it is already running it says so and does nothing. To stop it after the place in hand, make a file
REM called STOP in out\places_run\<game>\ (or close this window: the place in hand is built again next time).
cd /d "%~dp0"
title Blender build all - every place (BUILD 134)
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
echo The place build is running. Progress: out\places_run\ ^<game^> \PROGRESS.md   Log: logs\places_run.log
python -m forge.placesrun run %*
echo.
echo The place build has stopped. Double-click blender_build_all.bat to carry on where it stopped.
pause
