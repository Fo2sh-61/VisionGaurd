@echo off
echo.
echo  Smart Campus AI -- Stakeholder POC
echo  ====================================
echo.

:: Use root venv (contains all AI packages: torch, onnxruntime-gpu, ultralytics, etc.)
IF EXIST "..\venv\Scripts\activate.bat" (
    call ..\venv\Scripts\activate.bat
) ELSE IF EXIST "..\.venv\Scripts\activate.bat" (
    call "..\.venv\Scripts\activate.bat"
)

python app.py
pause
