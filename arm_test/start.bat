@echo off
rem Double-click to run the arm test. Extra options pass through, e.g.  start.bat --sim
cd /d "%~dp0"
rem Prefer the py launcher (python.org installer); "python" may be the Microsoft Store stub
py -3 --version >nul 2>&1
if errorlevel 1 (python run.py %*) else (py -3 run.py %*)
echo.
pause
