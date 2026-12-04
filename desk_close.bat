@echo off
rem BUILD 112 Part 3 - shuts the desk's door to the internet (closing its window does the same).
setlocal
cd /d "%~dp0"
title RPG Forge - shut the desk's door
if not exist "venv_mcp\Scripts\python.exe" (
  echo venv_mcp is missing: run mcp_setup.bat once first.
  pause
  exit /b 1
)
venv_mcp\Scripts\python.exe -m forge.deskserver.door --close
pause
