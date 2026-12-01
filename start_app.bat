@echo off
REM Starts the bot (with its API) and the web dashboard.
set PY=python
if exist "%~dp0..\.venv\Scripts\python.exe" set PY="%~dp0..\.venv\Scripts\python.exe"
if exist "%~dp0backend\.venv\Scripts\python.exe" set PY="%~dp0backend\.venv\Scripts\python.exe"

start "Rez bot" cmd /k "cd /d "%~dp0backend" && %PY% main.py"
cd /d "%~dp0frontend"
npm start
