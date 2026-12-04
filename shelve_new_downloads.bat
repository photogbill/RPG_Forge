@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Shelves whatever has been downloaded into local\libraries\ (Megascans from the launcher, BlenderKit, Sketchfab,
rem Smithsonian, The Base Mesh): one .glb each with its picture and licence. Blender runs on the processor, taking turns.
rem Nothing is downloaded and nothing is deleted. A download with no allowed licence is listed as refused and left alone.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
if not exist logs mkdir logs
echo Shelving new downloads... (a log goes to logs\shelve_new_downloads.log)
python -m forge.threed.shelf_local shelve --source all --who William 2>&1 | powershell -NoProfile -Command "$input | Tee-Object -FilePath logs\shelve_new_downloads.log -Append"
echo.
echo Then tell Claude, or run match_again.bat to look for picks among them.
pause
