@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3 is required.& pause & exit /b 1)
netstat -ano | findstr ":8765 " | findstr "LISTENING" >nul 2>nul || start "DetProf Web Server" python -m src.web.server --port 8765
timeout /t 2 /nobreak >nul
start "" http://localhost:8765
