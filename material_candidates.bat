@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Material candidates for named surfaces (BUILD 137): every candidate a game lists in
rem games\<game>\materials\slot_candidates\<name>.json, made in Filter Forge (processor) and Material Maker
rem (it waits for the graphics card between two 3D models), shown on the built places in Blender (processor),
rem and put side by side on one sheet for a pick.
rem   material_candidates.bat salt          make what is not made yet, then the pictures and the sheet
rem   material_candidates.bat salt sheet    only the pictures on the places and the sheet, from what is made
rem   material_candidates.bat salt final    make the picks (written into the list's "picked") at the final size
rem It runs only its own jobs, here in this window: it never stops or feeds the art worker or the world queue.
rem Close the window any time; run it again to carry on (what is made is never made again). Log: logs\materials.log
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
if "%~1"=="" (echo Say which list, e.g.  material_candidates.bat salt & pause & exit /b 1)
call venv\Scripts\activate.bat
set EXTRA=
if /i "%~2"=="sheet" set EXTRA=--sheet
if /i "%~2"=="final" set EXTRA=--final
if exist "engines\material_maker\material_maker.exe" (
  python -m forge.materials mm-lint
  if errorlevel 1 (echo A Material Maker graph does not fit this Material Maker. Tell Claude what this says. & pause & exit /b 1)
)
python -m forge.materials candidates --name %1 %EXTRA%
if errorlevel 1 (echo It stopped - tell Claude what the lines above say. & pause & exit /b 1)
echo.
echo Done. The sheet is in out\materials\^<game^>\candidates\%1\sheet.png (and REPORT.md beside it).
pause
