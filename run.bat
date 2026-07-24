@echo off
REM Windows wrapper. See run.py for the real logic.
cd /d "%~dp0"
python run.py %*
