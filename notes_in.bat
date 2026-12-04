@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Notes in, canon out (BUILD 131): drag text, Markdown or PDF files onto this file. Each is taken in for the open game:
rem read (a PDF with no text layer by OCR), an exported chat split into your words and the assistant's, every name checked
rem against canon. Then sort them in the Workbench: Story -> Notes. Nothing is changed until you press Canon, Later game or
rem Not used there. (You can also drop files in the game's notes_in\_drop folder and press "Take in" on that page.)
rem You never edit this file.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m forge.suite.notes_in %*
echo.
pause
