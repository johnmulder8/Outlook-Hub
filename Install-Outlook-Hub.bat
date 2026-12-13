@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  echo Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/ and enable the py launcher.
  goto failed
)
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from PySide6.QtWebEngineWidgets import QWebEngineView; import msal, msal_extensions, requests, tkinter"
if errorlevel 1 goto failed
echo installed>".venv\installed-v3.ok"
if /i "%~1"=="--no-launch" exit /b 0
powershell -NoProfile -Command "$s=New-Object -ComObject WScript.Shell; $d=[Environment]::GetFolderPath('Programs'); $l=$s.CreateShortcut((Join-Path $d 'Outlook Hub 3.0.lnk')); $l.TargetPath=(Join-Path (Get-Location) '.venv\Scripts\pythonw.exe'); $l.Arguments=[string][char]34+(Join-Path (Get-Location) 'shell.py')+[string][char]34; $l.WorkingDirectory=(Get-Location).Path; $l.Description='Outlook Hub'; $l.IconLocation=(Join-Path (Get-Location) 'outlookhub.ico')+',0'; $l.Save()"
if errorlevel 1 echo Start menu shortcut could not be created. Use Start-Outlook-Hub.bat instead.
echo Installation complete. Launching Outlook Hub...
call Start-Outlook-Hub.bat
exit /b %errorlevel%
:failed
echo Installation failed. Check Python 3.12 and internet connectivity, then retry.
pause
exit /b 1
