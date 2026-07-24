@echo off
REM Windows wrapper. See setup.py for the real logic.
cd /d "%~dp0"
python setup.py %*
