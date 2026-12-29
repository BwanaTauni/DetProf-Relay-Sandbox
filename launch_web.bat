@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || goto :fail
if not exist "requirements.txt" goto :bad_folder
if not exist "src\web\server.py" goto :bad_folder
set "PY=%CD%\.venv\Scripts\python.exe"
if exist "%PY%" goto :check_venv

echo Creating a private Python environment...
py -3.12 -c "import sys; sys.exit(sys.maxsize <= 2**32)" >nul 2>&1
if not errorlevel 1 goto :make_312
py -3 -c "import sys; sys.exit(not (sys.maxsize > 2**32 and (3,11) <= sys.version_info[:2] <= (3,14)))" >nul 2>&1
if not errorlevel 1 goto :make_py
python -c "import sys; sys.exit(not (sys.maxsize > 2**32 and (3,11) <= sys.version_info[:2] <= (3,14)))" >nul 2>&1
if errorlevel 1 goto :no_python
python -m venv .venv
goto :check_creation
:make_312
py -3.12 -m venv .venv
goto :check_creation
:make_py
py -3 -m venv .venv
:check_creation
if errorlevel 1 goto :fail
:check_venv
if not exist "%PY%" goto :bad_venv
"%PY%" -c "import sys; sys.exit(not (sys.maxsize > 2**32 and (3,11) <= sys.version_info[:2] <= (3,14)))" >nul 2>&1
if errorlevel 1 goto :bad_venv

echo Checking dependencies...
"%PY%" -c "import numpy, shapely, pyembroidery; from importlib.metadata import version; assert (version('numpy'),version('shapely'),version('pyembroidery'))==('2.4.6','2.2.0','1.5.1')" >nul 2>&1
if not errorlevel 1 goto :port
echo Installing the pinned requirements into .venv...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto :fail
"%PY%" -c "import numpy, shapely, pyembroidery"
if errorlevel 1 goto :fail

:port
set "PORT=8765"
"%PY%" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',8765)); s.close()" >nul 2>&1
if not errorlevel 1 goto :launch
echo Port 8765 is already in use. Trying 8766...
set "PORT=8766"
"%PY%" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',8766)); s.close()" >nul 2>&1
if errorlevel 1 goto :ports_busy

:launch
echo Starting DetProf at http://127.0.0.1:%PORT% ...
start "DetProf Web Server" "%PY%" -m src.web.server --host 127.0.0.1 --port %PORT%
if errorlevel 1 goto :fail
"%PY%" -c "import time, urllib.request, webbrowser, sys; url='http://127.0.0.1:%PORT%'; health=url+'/api/health'; exec('for i in range(60):\n try:\n  urllib.request.urlopen(health,timeout=1).close()\n except OSError:\n  time.sleep(0.5)\n else:\n  webbrowser.open(url)\n  sys.exit(0)\nsys.exit(1)')"
if errorlevel 1 goto :server_failed
exit /b 0

:bad_folder
echo Extract the complete ZIP first and run launch_web.bat in its root.
goto :fail
:no_python
echo Install 64-bit Python 3.12 from python.org, then run this file again.
goto :fail
:bad_venv
echo Existing .venv is not a supported 64-bit Python environment.
echo Rename .venv to .venv-old and run this file again.
goto :fail
:ports_busy
echo Ports 8765 and 8766 are busy. Close the other DetProf server and retry.
goto :fail
:server_failed
echo The server did not respond. Check the DetProf Web Server window.
echo If the browser did not open, try http://127.0.0.1:%PORT%
:fail
echo.
echo DetProf launch did not complete.
pause
exit /b 1
