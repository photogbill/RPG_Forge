@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Real materials on things already made: a shelf material's true normal, roughness and occlusion (Poly Haven,
rem ambientCG; CC0) laid onto each made prop and building of the game's list, keeping its own colour. Blender and the
rem processor only: the graphics card and the art are never touched. Each result that passes its checks (its colour
rem kept, its geometry the same, real detail added) goes to Art -> Review & approve as a new try beside the old one,
rem with strips of both under a moving light. Nothing is approved and nothing is written over.
rem Running it again carries on where it stopped. To stop it after the thing in hand, double-click it with STOP:
rem   real_materials.bat              run (or carry on)
rem   real_materials.bat STOP         stop after the thing in hand
rem   real_materials.bat status       how far it got
rem   real_materials.bat measure      measure every thing as it is (out\real_materials\^<game^>\BEFORE.md)
rem Log: logs\real_materials.log. The list: out\real_materials\^<game^>\RUN.md
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
if /i "%~1"=="STOP" (
  if not exist out\real_materials mkdir out\real_materials
  for /d %%G in (out\real_materials\*) do echo stop> "%%G\STOP"
  echo It stops after the thing in hand. Delete the STOP files in out\real_materials\ to let it run again.
  goto :end
)
if "%~1"=="" (
  for /d %%G in (out\real_materials\*) do if exist "%%G\STOP" del "%%G\STOP"
  start "real materials" /belownormal /wait python -m forge.materials.realmat_run run
) else (
  python -m forge.materials.realmat_run %*
)
:end
echo.
pause
