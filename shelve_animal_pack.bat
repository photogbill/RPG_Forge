@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem BUILD 102: puts the animal pack (local\libraries\quaternius_animals, CC0) on the Libraries shelf with its licence
rem line and writes the pack's sheet beside it (bones, rest measurements, clips). Run it once, after
rem put_in_waiting_changes.bat has put BUILD 102 in. It copies the pack's glTF files onto the shelf (about 36 MB); the
rem original stays where it is. It does not touch the art queue or the graphics card.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m forge.threed.animal_library read local\libraries\quaternius_animals
python -m forge.library import folder local\libraries\quaternius_animals\glTF --source quaternius --licence "CC0 1.0 (Quaternius, Ultimate Animated Animals, July 2021; credit: Animal motions: Quaternius (CC0))" --name quaternius_ultimate_animated_animals --kind model --who "Claude Opus"
echo.
pause
