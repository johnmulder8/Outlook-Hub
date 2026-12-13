"""Gmail in a supported, separately installed browser; no embedded OAuth or cookie copying."""
import os
from pathlib import Path
import subprocess
from workspace import gmail_profile_path

GMAIL_URL='https://mail.google.com/mail/u/0/#inbox'

def find_browser(preferred=None):
    # Only fixed, conventional installation paths; no shell expansion or arbitrary command.
    roots=[Path(v) for k in ('PROGRAMFILES(X86)','PROGRAMFILES','LOCALAPPDATA') if (v:=os.environ.get(k))]
    locations={'edge':Path('Microsoft/Edge/Application/msedge.exe'),'chrome':Path('Google/Chrome/Application/chrome.exe')}
    choices=[preferred] if preferred in locations else ['edge','chrome']
    for kind in choices:
        for root in roots:
            path=root/locations[kind]
            if path.is_file():return kind,path
    raise RuntimeError('Microsoft Edge or Google Chrome is required. If you used this mailbox before, reinstall its original browser to retain the same session.')

def launch_args(browser, profile, url=GMAIL_URL):
    if url not in (GMAIL_URL,'https://calendar.google.com/','https://contacts.google.com/'):
        raise ValueError('Unsupported Gmail destination.')
    return [str(browser),f'--user-data-dir={profile}', '--no-first-run', '--new-window', url]

def open_gmail(ident, url=GMAIL_URL):
    root=gmail_profile_path(ident);root.mkdir(parents=True,exist_ok=True)
    # Keep each account on its initial browser; do not share a Chromium data dir between vendors.
    marker=root/'browser.txt'
    preferred=marker.read_text(encoding='ascii').strip() if marker.exists() else None
    if preferred is not None and preferred not in ('edge','chrome'):raise RuntimeError('Invalid Gmail browser preference.')
    kind,browser=find_browser(preferred)
    if preferred is None:marker.write_text(kind,encoding='ascii')
    return subprocess.Popen(launch_args(browser,root/kind,url),shell=False)
