@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto UseLauncher
python app.py --open
goto Done
:UseLauncher
py -3 app.py --open
:Done
if errorlevel 1 pause
