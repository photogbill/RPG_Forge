@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Packs you downloaded by hand (Kenney, Quaternius, texture.ninja and other free packs) onto the Libraries
rem shelf (library\) with their licence lines. Put the zips, or folders already unpacked, in local\downloads_in\
rem and run this. Each pack is read for its licence: CC0 / public domain / CC-BY go on the shelf; anything
rem non-commercial, or with no licence it can read, is moved to local\downloads_in\_held\ with a note saying why.
rem Shelved zips move to local\downloads_in\_done\. Nothing is deleted. Report: out\reports\PACKS_INTAKE.md.
rem   packs_intake.bat          take everything waiting
rem   packs_intake.bat list     show what is waiting and the licence each shows, changing nothing
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
if not exist local\downloads_in mkdir local\downloads_in
call venv\Scripts\activate.bat
python -m forge.packs_intake %*
echo.
pause
