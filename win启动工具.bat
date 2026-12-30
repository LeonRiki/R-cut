@echo off
setlocal
cd /d "%~dp0" || exit /b 1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\launch.ps1" %*
if errorlevel 1 (
  echo R-cut startup failed. Check the message above and retry.
  if not defined CI pause
  exit /b 1
)
