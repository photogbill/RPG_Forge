@echo off
setlocal
cd /d "%~dp0"
echo == RPG_Forge: undo the local commits that were too big to push ==
echo The Libraries shelf (downloaded texture and model packs, many GB) got into two commits
echo that never reached GitHub. This undoes those commits. No file on this PC is deleted or changed.
echo.
where git >nul 2>nul
if errorlevel 1 goto nogit
if exist .git\index.lock (
  echo A git lock is in the way. Close any other git window, then press a key and it will be cleared.
  pause
  del .git\index.lock
)
set AHEAD=0
for /f %%i in ('git rev-list --count origin/main..HEAD') do set AHEAD=%%i
echo Commits here that GitHub does not have: %AHEAD%
if "%AHEAD%"=="0" goto nothing
git tag -f before_big_file_fix
git reset --soft origin/main
if errorlevel 1 goto failed
echo.
echo Done: the commits are undone and their changes are waiting to be committed again.
echo push.bat runs now. It leaves out everything .gitignore excludes, shows how big the push is,
echo and stops by itself if it is over 300 MB.
echo.
pause
call push.bat
exit /b

:nothing
echo Nothing to undo. Run push.bat as usual.
pause
exit /b
:failed
echo The undo did not work. Nothing was changed. Tell Claude what git said above.
pause
exit /b 1
:nogit
echo git is required: https://git-scm.com/download/win
pause
exit /b 1
