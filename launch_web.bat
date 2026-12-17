@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3 is required.& pause & exit /b 1)
start "DetProf Web Server" /b python -m src.web.server --port 8765
timeout /t 2 /nobreak >nul
start "" http://localhost:8765
echo Close the server console to stop DetProf Web Studio.
