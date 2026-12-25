@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe duel_buffered.py --test
pause
