@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem Installs what Notes needs to read PDFs (BUILD 131): pypdf (the text layer), pypdfium2 and rapidocr (pages with no text
rem layer, read offline by OCR, on the processor). Into the forge's own venv; nothing goes to C:. Run it once.
if not exist venv (echo Run install.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m pip install pypdf pypdfium2 rapidocr_onnxruntime
echo.
echo Done. Notes can now read PDFs, scanned ones too.
pause
