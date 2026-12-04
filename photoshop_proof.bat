@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem The Photoshop bridge, the real run (BUILD 116 Part 2). It asks before each part: switch the bridge on, Photoshop's
rem licence line (once), a clean cut-out of one real picture (Photoshop's and the Studio's side by side), one of your
rem Actions over copies of three real pictures, then switch the bridge off or leave it on for Claude to drive.
rem Everything lands in Art - Review and approve. Nothing is deleted. Generative work is NOT run here (it spends credits).
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m forge.plugins.photoshop.proof %*
echo.
pause
