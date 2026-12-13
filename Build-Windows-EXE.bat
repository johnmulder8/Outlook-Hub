@echo off
setlocal
cd /d "%~dp0"
call Install-Outlook-Hub.bat --no-launch
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install "pyinstaller>=6,<7"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name OutlookHub3 --icon outlookhub.ico --add-data "outlookhub.ico;." --collect-all msal --collect-all msal_extensions --hidden-import pystray._win32 --collect-all winotify shell.py
if errorlevel 1 goto failed
echo Built dist\OutlookHub3\OutlookHub3.exe. Keep the entire folder together; unsigned local build.
pause
exit /b 0
:failed
echo Build failed. Review the error above.
pause
exit /b 1
