@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem The Filter Forge palette (2026-11-12): one small picture of EVERY texture filter you own, with its number -
rem so nobody has to screenshot the library. About 4,200 renders at 384 px; CPU only, no ComfyUI. Roughly three hours.
rem Start it when nothing else is rendering (after first_place.bat and materials_round2.bat) and leave it.
rem Close the window any time; run it again to carry on. When it ends it opens the palette page.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
if not exist out mkdir out
echo Listing the filters ...
python -m forge filter-forge list --all > out\filter_forge_list.txt 2>&1
python games\turing_accords\ff_palette.py plan
if errorlevel 1 (echo Could not plan the palette - tell Claude what the line above says. & pause & exit /b 1)
python -m forge submit games\turing_accords\batches\ff_palette_all.json --skip-done
echo.
echo Rendering in Filter Forge until the queue is empty ...
python -m forge worker --once
echo.
echo Building the palette ...
python games\turing_accords\ff_palette.py sheets
if exist "games\turing_accords\ref\ff_palette\all\index.html" start "" "games\turing_accords\ref\ff_palette\all\index.html"
echo.
echo Done. Tell Claude "the palette is finished".
pause
