@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" call Install-Outlook-Hub.bat --no-launch
if errorlevel 1 goto failed
if not exist ".venv\installed-v3.ok" call Install-Outlook-Hub.bat --no-launch
if errorlevel 1 goto failed
".venv\Scripts\python.exe" shell.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo Launch failed. Review the message above. Try Install-Outlook-Hub.bat again.
pause
exit /b 1
