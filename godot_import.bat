@echo off
REM godot_import.bat - bring the open game's Godot project up to date with its files (new models, pictures, sounds).
REM Runs Godot headless on this computer; its log is in out\godot\<stamp>_import\log.txt.
setlocal
cd /d "%~dp0"
if not exist venv goto noinstall
call venv\Scripts\activate.bat
python -m forge.godotops import --wait
pause
exit /b
:noinstall
echo Run install.bat first.
pause
