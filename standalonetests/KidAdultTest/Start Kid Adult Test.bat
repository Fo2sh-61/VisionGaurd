@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" kid_adult_test.py %*
if errorlevel 1 pause
