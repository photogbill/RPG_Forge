@echo off
rem BUILD 112: checks the desk (another assistant's seat at the game's desk). Opens nothing to the internet; changes nothing.
setlocal
cd /d "%~dp0"
title RPG Forge - desk check
if not exist "venv_mcp\Scripts\python.exe" (
  echo venv_mcp is missing: run mcp_setup.bat once first.
  pause
  exit /b 1
)
echo The desk's connector: its tools and what waits at the desk.
venv_mcp\Scripts\python.exe -m forge.deskserver --check
echo.
echo The desk's quick tests:
if exist "venv\Scripts\python.exe" venv\Scripts\python.exe -m pytest -q tests\test_build112_desk.py -p no:cacheprovider
echo.
echo Log: logs\desk_^<date^>.log
pause
