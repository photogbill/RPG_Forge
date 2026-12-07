@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem BUILD 135 Part 2: after an upscale job of colour maps has run, pack each map into a copy of its model and file it
rem in Art - Review and approve, beside the one it came from. Usage: texup_take.bat JOBID (the job id is in the letter).
if "%~1"=="" (
  echo Give the upscale job id, for example: texup_take.bat 20261203-234046-texup_b135_soft_textures-58ab
  pause
  exit /b 1
)
if not exist logs mkdir logs
"venv\Scripts\python.exe" -m forge.threed.texup take %1 --who "the forge (texup)" >> logs\texup_take.log 2>&1
type logs\texup_take.log
pause
