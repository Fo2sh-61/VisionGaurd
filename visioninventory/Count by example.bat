@echo off
cd /d %~dp0
countgd_env\Scripts\python.exe gui.py
if errorlevel 1 pause
