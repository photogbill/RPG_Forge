@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Downloads open-licence models (Sketchfab CC0, Smithsonian CC0) through their official APIs, from the list in
rem local\libraries\open3d_wanted.json, then shelves them. NOT Fab (its terms forbid scripts) and NOT BlenderKit (its own
rem add-on does that). Your token and key are typed here, kept only in this window, and never written to a file.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
if not exist logs mkdir logs
echo.
echo  Sketchfab: your API token is on https://sketchfab.com/settings/password (scroll to "API Token").
echo  Smithsonian: a free key from https://api.data.gov/signup/  (press Enter to skip either one)
echo.
set /p SKETCHFAB_TOKEN=Paste your Sketchfab API token (or Enter to skip): 
set /p SI_API_KEY=Paste your api.data.gov key for the Smithsonian (or Enter to skip): 
echo.
echo Looking up the list (one request a second)...
python -m forge.threed.fetch_open3d plan 2>&1 | powershell -NoProfile -Command "$input | Tee-Object -FilePath logs\download_open_models.log -Append"
echo Downloading the best CC0 match for each line...
python -m forge.threed.fetch_open3d fetch --per-line 1 2>&1 | powershell -NoProfile -Command "$input | Tee-Object -FilePath logs\download_open_models.log -Append"
echo Shelving them...
python -m forge.threed.shelf_local shelve --source all --who William 2>&1 | powershell -NoProfile -Command "$input | Tee-Object -FilePath logs\download_open_models.log -Append"
set SKETCHFAB_TOKEN=
set SI_API_KEY=
echo.
echo Done. Tell Claude: it judges every download from the game camera before anything is picked.
pause
