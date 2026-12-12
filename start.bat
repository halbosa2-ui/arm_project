@echo off
rem Double-click to run. Extra options pass through, e.g.  start.bat --dry-run --demo
cd /d "%~dp0"
python run.py %*
pause
