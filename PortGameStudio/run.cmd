@echo off
setlocal
set "STUDIO_PY=%~dp0..\Workspace\port-game-studio-env\Scripts\pythonw.exe"
if not exist "%STUDIO_PY%" (
  echo Run setup.ps1 first to install the application environment.
  pause
  exit /b 1
)
start "Port Game Studio" "%STUDIO_PY%" "%~dp0main.py"
