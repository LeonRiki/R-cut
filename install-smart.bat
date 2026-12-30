@echo off
cd /d "%~dp0"
py -3.12 -m venv .smart-venv || py -3.13 -m venv .smart-venv || goto failed
.smart-venv\Scripts\python.exe install_smart.py || goto failed
echo SmartCut installed.
pause
exit /b 0
:failed
echo Installation failed. Check Python 3.12 or 3.13 and network access.
pause
exit /b 1
