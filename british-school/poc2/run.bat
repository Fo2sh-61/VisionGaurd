@echo off
echo.
echo  Smart Campus AI -- POC2: Cross-Camera Tracking
echo  ================================================
echo.

call "%~dp0..\.venv\Scripts\activate.bat"

python "%~dp0app.py"
pause
