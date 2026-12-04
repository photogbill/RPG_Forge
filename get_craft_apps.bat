@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Gets the three Craft apps the forge uses (BUILD 116 Part 3): TextureCraft 0.6.1, EffectCraft 0.25.1, VectorCraft 0.24.1,
rem each the portable Windows build of the release pinned in forge\plugins\craft\apps.py, from the project's own GitHub
rem releases (about 300 MB in all). Each download is checked against the pinned sha256 and md5 before it is unpacked into
rem engines\craft\<app>\<version>\; one that does not match is left in _xfer\craft_dl and not unpacked. What is already
rem here is not fetched again. Their licence line (MIT OR Apache-2.0, as the release's own files say) goes into your tool
rem register. Nothing is written to C: by this; TextureCraft's own window keeps its settings in %%APPDATA%%\TextureCraft.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m forge.plugins.craft.apps get
echo.
python -m forge.toolsreg
echo.
pause
