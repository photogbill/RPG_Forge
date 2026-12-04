@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem The pack downloader: many CC0 textures, HDRI skies or models at once from Poly Haven or ambientCG, onto the
rem Libraries shelf (library\) with their licence lines. It asks one question at a time, shows you the plan (how many,
rem how many MB, what is already on the shelf) and downloads only after you type Y. Run it again to carry on after a
rem stop. Put a file named STOP in library\_fetch\ to stop it after the asset in hand. Log: logs\fetch_<date>.log.
rem   fetch_assets.bat                       the questions
rem   fetch_assets.bat run ^<plan name^>        carry on with a plan
rem   fetch_assets.bat status                every plan and how far it got
rem   fetch_assets.bat credits               writes out\reports\CREDITS_ASSETS.md
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
if "%~1"=="" (python -m forge.fetch ask) else (python -m forge.fetch %*)
echo.
pause
