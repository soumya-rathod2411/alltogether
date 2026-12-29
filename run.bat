@echo off
cd /d "%~dp0"
if not exist .venv py -3.12 -m venv .venv || goto :fail
.venv\Scripts\python -m pip install -q -r requirements.txt || goto :fail
.venv\Scripts\python run.py
if errorlevel 1 goto :fail
exit /b 0
:fail
pause
