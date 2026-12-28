@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Anima StoryBoard
if not exist ".venv\Scripts\python.exe" (
  echo First start: preparing its own Python environment...
  py -3.11 -m venv .venv || python -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import aiohttp, PIL" 2>nul
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" server.py --open
if errorlevel 1 pause
exit /b
:fail
echo Could not prepare the environment. See the message above.
pause
