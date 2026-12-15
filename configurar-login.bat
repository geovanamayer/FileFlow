@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m app.server_credentials
if errorlevel 1 pause
