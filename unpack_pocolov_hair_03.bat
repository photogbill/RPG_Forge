@echo off
rem BUILD 115 Part 0: Pocolov Hair 03 came from Fab as a .rar, which Blender cannot open.
rem This unpacks it beside itself with Windows' own tar (it reads .rar), so the hair inventory can open it next time.
rem Nothing is deleted; the log is local\hair_trial_115\logs\unpack_pocolov_hair_03.log
setlocal
set "SRC=D:\RPG_Forge\local\libraries\megascans\Pocolov Hair 03-2257098d\pocolov-hair-03\source"
set "DST=%SRC%\pocolov_hair_03__unpacked"
set "LOG=D:\RPG_Forge\local\hair_trial_115\logs\unpack_pocolov_hair_03.log"
if not exist "D:\RPG_Forge\local\hair_trial_115\logs" mkdir "D:\RPG_Forge\local\hair_trial_115\logs"
echo %date% %time% unpacking "%SRC%\Hair3.rar" >> "%LOG%"
if not exist "%DST%" mkdir "%DST%"
tar -xvf "%SRC%\Hair3.rar" -C "%DST%" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo.
  echo Windows' tar could not open Hair3.rar. Right-click it in Explorer, choose Extract All ^(or 7-Zip^), and extract into:
  echo   %DST%
  echo %date% %time% FAILED >> "%LOG%"
) else (
  echo.
  echo Unpacked into %DST%
  dir /b "%DST%"
  echo %date% %time% done >> "%LOG%"
)
pause
