@echo off
setlocal
powershell -NoProfile -Command "$p=Join-Path ([Environment]::GetFolderPath('Programs')) 'Outlook Hub 3.0.lnk'; Remove-Item -LiteralPath $p -ErrorAction SilentlyContinue; Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'OutlookHub3' -ErrorAction SilentlyContinue"
echo Removed the v3 Start menu shortcut and startup entry. Close Outlook Hub and delete its extracted program folder if desired.
echo Account profiles, v2 settings and encrypted Graph tokens are retained in %%LOCALAPPDATA%%\OutlookHub. See README for privacy cleanup.
pause
