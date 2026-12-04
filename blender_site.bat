@echo off
rem Gives Blender's own Python the Pillow package the forge's checks need (BUILD 128). Writes only inside this folder.
cd /d "%~dp0"
python tools\blender_site.py
pause
