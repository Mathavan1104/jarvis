@echo off
title JARVIS
cd /d "%~dp0"
rem Stop the Intel Fortran runtime (via scipy/openWakeWord) from killing the
rem whole process on a console close/Ctrl event ("forrtl: error (200)").
set "FOR_DISABLE_CONSOLE_CTRL_HANDLER=1"
if not exist ".venv\Scripts\python.exe" (
  echo Run INSTALL_EVERYTHING.bat first.
  pause
  exit /b 1
)
set "OLLAMA=ollama"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
start "ollama-server" /min "%OLLAMA%" serve
".venv\Scripts\python.exe" jarvis.py %*
pause
