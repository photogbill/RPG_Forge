@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Pictures to paint from - RPG_Forge
rem BUILD 126: clean pictures of a place for the painter - flat light, no haze, no lens, nobody in it - with the game's own
rem depth and a picture of what each pixel is, from the walking camera and straight down in 20 m tiles.
rem   paint_source.bat all                  every place of the game (Linden Mills and Sarah's house: about 15 minutes)
rem   paint_source.bat linden_mills_court   one place
rem   paint_source.bat bills_house walk     one camera only (walk or ground)
rem The game opens and closes by itself for each place. Keep the graphics card free (it says so and stops if it is not).
rem The sets land in out\paint_source\turing_accords\<place>\, each place with contact.png (colour | depth | what).
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
if "%~1"=="" (python -m forge.suite.paint_source turing_accords all) else (python -m forge.suite.paint_source turing_accords %*)
echo.
pause
