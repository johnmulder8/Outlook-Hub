@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" goto failed
powershell -NoProfile -Command "$s=New-Object -ComObject WScript.Shell; $d=[Environment]::GetFolderPath('Programs'); $l=$s.CreateShortcut((Join-Path $d 'Outlook Hub 3.0.lnk')); $l.TargetPath=(Join-Path (Get-Location) '.venv\Scripts\pythonw.exe'); $l.Arguments=[string][char]34+(Join-Path (Get-Location) 'shell.py')+[string][char]34; $l.WorkingDirectory=(Get-Location).Path; $l.Description='Outlook Hub'; $l.IconLocation=(Join-Path (Get-Location) 'outlookhub.ico')+',0'; $l.Save()"
if errorlevel 1 goto failed
echo Shortcut updated. If the old pinned icon persists, unpin and repin the new shortcut.
pause
exit /b 0
:failed
echo Could not update shortcut. Run Install-Outlook-Hub.bat if the app is not installed.
pause
exit /b 1
