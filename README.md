# Outlook Hub 3.7 — Windows hybrid edition

A MultiMail-inspired workspace for grouped Outlook and Gmail accounts. Outlook webmail remains embedded; Gmail uses separate, supported Edge or Chrome browser windows. The advanced Microsoft Graph manager remains an Outlook-only companion. This is an independent prototype, not an official Microsoft or MultiMail product.

## Upgrade from 3.0–3.6 (no account reset)

1. Completely exit Outlook Hub and the advanced manager (including tray icons).
2. Extract the 3.7 ZIP into a temporary folder. Open its `OutlookHub-v3` folder and copy all its contents into your existing 3.x program folder (the folder with `shell.py` and `Start-Outlook-Hub.bat`). Choose Replace files. Do not remove `.venv`, your user data or profile folders. If you use the EXE build, rebuild it with `Build-Windows-EXE.bat` or launch the updated source version instead.
3. Double-click `Start-Outlook-Hub.bat`. The title should say 3.7. Existing workspace metadata, profile IDs and login storage paths remain unchanged; Microsoft can still require reauthentication.
4. Open each mailbox's Inbox and expand the Outlook folder pane. The sidebar should update within about one second after the active Outlook page renders a supported count. Hover over the account to see the count source. Ads are blocked by default. To turn off blocking, open Settings, uncheck **Block Outlook web advertisements (experimental)** and refresh Outlook.

Version 3.7 does not require new Python dependencies beyond 3.6. Gmail requires an installed Edge or Chrome browser. Before upgrading, optionally back up `workspace-v3.json` while the app is closed; 3.7 migrates the account type schema and older versions cannot read it. Do not share the backup. If installing in a different folder, run the installer and, if you use Windows startup, turn startup off and back on from Settings to update its path. Do not run both copies at once.

## Quick start (Windows 10/11, 64-bit)

1. Extract the entire ZIP into a permanent folder, e.g. `C:\Users\YourName\OutlookHub-v3`. Do not run scripts inside the ZIP.
2. Install **64-bit Python 3.12** from https://www.python.org/downloads/windows/ (include the Python launcher and Tcl/Tk). Internet access is required for first setup. No admin rights are normally needed for the app.
3. Double-click `Install-Outlook-Hub.bat`. It creates a local `.venv`, installs dependencies from the package index, checks imports, attempts to create a Start menu shortcut and launches the workspace. It may download several hundred MB of Qt/Chromium dependencies. If you prefer no shortcut, use `Start-Outlook-Hub.bat`, which installs missing dependencies automatically.
4. Click **+ Add account**, enter a display name and optional email, select Outlook or Gmail, choose a group and icon color. For Outlook, choose the sign-in route (Personal or Work / school); this is not an account type. For Gmail, select the account and click **Open Gmail in its browser window**. Sign in at the provider, verify the email identity and complete MFA if needed.
5. Create groups with **+ Add group**. Click group headers to expand/collapse. Drag an account above/below another account to insert it, or onto a group header to append it, even when empty or collapsed. Clear search before dragging. Right-click groups to rename, reorder, delete or add an account. Right-click accounts to edit or move them without dragging.
6. Open **Settings → Open advanced mail manager** for unified mail, bulk actions, sync, notifications, AI, and Graph calendar/contact tools. See the next section before connecting real accounts there.

Run `Demo-Outlook-Hub.bat` to try the sidebar with three fictional profiles and offline preview pages. The advanced manager launched from this preview is demo-only, and Microsoft Graph sign-in is disabled in that mode. No real workspace settings are changed. The offline preview does not simulate the actual Outlook website.

## What's new in 3.7

- Persistent custom groups with a fixed Ungrouped section, group names, ordering, and collapsed state. All existing mailboxes migrate to Ungrouped. Deleting a group moves its members to Ungrouped without deleting any account or its browser data. Groups can be reordered from their right-click menu; accounts can be reordered within or moved across groups by dragging, or moved using the right-click menu.
- Account type is now Outlook or Gmail. Outlook Personal and Work / school sign-in routes are retained separately so existing UUIDs, profile paths, and login sessions remain unchanged. Provider and Outlook route are intentionally immutable for existing accounts; add another account if a different provider or route is needed.
- Search includes group names, mailbox names, email labels, and provider. During search, matching accounts in collapsed groups become visible without changing saved collapse state; drag/drop is disabled until the search is cleared.
- Gmail accounts have an isolated browser profile at `%LOCALAPPDATA%\OutlookHub\gmail-profiles-v3\<UUID>`. Edge is preferred when installed; Chrome is the fallback. The selected browser is recorded in `browser.txt`, so the same browser is used on later launches. Gmail opens in a normal supported browser window with an address bar, not an embedded Qt login page. Sign into the intended Google account, preferably only one account per profile. The Gmail Mail/Calendar/Contacts toolbar buttons launch the relevant Google service in that same profile. Gmail windows are separate from the Hub and are not automatically launched during background warm-up; close them independently. They provide Gmail's normal read, send, search, labels, filters, attachments and settings features.
- Gmail unread counts, notifications, unified inbox, and Graph integration are **not implemented**. Gmail counts are unavailable, not zero; the sidebar total is marked incomplete. Existing Outlook count detection, icon, Graph companion and ad blocker remain unchanged. Google's embedded OAuth restrictions are the reason for the separate browser approach: https://developers.google.com/identity/protocols/oauth2/native-app and https://support.google.com/accounts/answer/7675428.
- Removing a Gmail sidebar entry does not close external windows, sign out of Google or delete local browser data. Close its browser windows, sign out if desired, and delete the specific profile folder only if you want to erase local sessions. Never share the profile folders. Do not copy cookies between browsers. Gmail may require reauthentication due to provider policy.

## Retained improvements from 3.6

- The unread parser recognizes verified Inbox rows that contain decorative icons and folder action controls even after their numeric badge is removed. It also normalizes folder-peer accessibility labels and supports unread-first labels. It still refuses to infer zero from an unverified folder or ambiguous content.
- Only positive counts get red badges. Zero and unknown have no badge. Last-known positive counts remain red without a tilde; hover to see their age and whether they are live, last known or unavailable. Header shows account count and sum of available values; `*` means the total includes last-known values or omits unavailable accounts. Hover for details. No count is persisted to disk.
- Active mailbox sampled every second; loaded background mailboxes every three seconds. Pages are kept in Qt's Active lifecycle state, but Outlook and Chromium may still delay background updates. A stalled request retries after 12 seconds. No automatic page reloads.
- With the existing background startup preference enabled, all Outlook accounts are loaded in saved order, staggered three seconds apart. This can use substantial RAM with many accounts. Disable **Load Outlook mailboxes in background at startup (uses more memory)** or unload individual views to reduce usage. Graph fallback remains optional.
- New multi-resolution envelope application icon for the window, tray, shortcut and optional executable build. Run `Refresh-Windows-Icon.bat` after replacing files if you use the old Start menu shortcut. If Windows caches a pinned icon, unpin and repin. Rebuild a previously compiled EXE to update its icon.
- The working ad blocker, account IDs and browser storage paths are preserved.

## Features retained from 3.4

- The Workspace and All accounts / Advanced sidebar buttons are removed. Settings → Open advanced mail manager opens the same Graph companion; the existing tray shortcut remains available. Clicking the Settings launch button also applies any changed preferences.
- On launch, the last selected mailbox opens automatically, or the first account if no valid last account exists. With no accounts, the welcome page remains. Removing the active account selects another if available.
- The sidebar header reports the number of accounts and the sum of live and last-known Inbox unread counts. Unopened or unavailable counts are omitted and the total is marked with an asterisk when incomplete. The totals include all accounts, even during search.
- Search by display name, optional email address or account type. Search is case-insensitive and matches all entered words. Drag reordering is disabled while searching; clear the search to reorder.
- Click the menu icon (☰) at the left of the main toolbar to hide/show the entire sidebar. Drag the divider to resize the visible sidebar (215–520 pixels). Width and collapsed state are saved locally. Reopen the sidebar to access Settings and account controls.
- The 3.3 ad blocker, separate account badges and one-second active polling are retained. The same workspace-v3.json and web-profiles-v3 UUID storage paths are retained. Login persistence still depends on Microsoft's session policy.

## Two complementary modes

| Capability | Outlook web workspace | Advanced companion window |
| --- | --- | --- |
| Account sign-in | Real Outlook website, independent Qt WebEngine profile per account | Microsoft OAuth system-browser sign-in via Graph |
| Multiple accounts | Sidebar with icon, label, drag reorder, per-account profile | Unified list and per-account selection |
| Calendar/contacts | Real Outlook web pages | Basic Graph calendar/contact CRUD |
| Attachments | Outlook's native interface and explicit save dialog | Graph file attachments up to 25 MB |
| Mail send, reply, archive, trash | Native Outlook web UI | Cross-account Graph actions and confirmation for bulk changes |
| Unified inbox / search | Not merged; click individual accounts | Unified inbox, search loaded messages, load more |
| Auto sync and new-mail alerts | Website's own behavior, not monitored by the shell | Poll every 120 seconds by default; aggregate Windows notifications |
| Unread badges | Web Inbox count for loaded views; optional Graph fallback; otherwise `–` | Graph Inbox unread counts |
| Sorting and AI | Native Outlook functionality if available | Local keyword categories and optional local Ollama summaries |
| Dark mode | Workspace shell theme; set Outlook's theme independently | Separate saved appearance setting |
| Tray and startup | Optional shell tray and Windows sign-in startup | Existing tray and optional cached account reconnect; configure startup in shell |

The two sign-ins are **independent**. Browser cookies are not extracted, shared with Graph, or used to obtain API tokens. Adding a web profile does not automatically authorize Graph mail access. The advanced manager opens in its own window rather than being embedded in the web view. If it is already open, select its window from the Windows taskbar or tray. To exit the workspace completely, exit the advanced manager first to avoid interrupting mailbox writes.

## Connect Graph for unified management (optional for sidebar unread totals)

Web-only operation does **not** require Entra registration. For the advanced manager, follow the Microsoft registration and permissions steps in `V2-Advanced-Guide.md` under **Connect your real accounts**. Those steps still apply; use the **Settings → Open advanced mail manager** button instead of the old launcher. Existing encrypted token files and v2 preferences are reused. Close v2 before using the v3 companion, and disable the old v2 startup entry if it was enabled.

Required delegated Graph permissions: `User.Read`, `Mail.ReadWrite`, `Mail.Send`, `Calendars.ReadWrite`, `Contacts.ReadWrite`. Register a public desktop client with `http://localhost` redirect URI and enable appropriate account types. Do not create a secret or bypass organizational policies. Sign in separately for each account via the advanced manager's + Add / sign in button.

### Sidebar unread badges and ad blocking

- No Graph registration is required for the web-based count reader. The active mailbox is checked every second, other loaded views every three seconds, and ad removal still runs every five seconds. Version 3.3 recognizes confirmed full-width plain Inbox rows even if Outlook removes the badge entirely at zero, prioritizes visible numbers over stale accessibility labels, and prefers a recognizable main folder group over Favorites. If the page contains no reliable evidence of the count, it does not invent a zero. All mailboxes use a 20-second freshness window, then keep a last-known sample with tooltip status until a fresh count is received or the view is unloaded or leaves Outlook. The count is never made zero merely because a sample is unavailable. The badge is painted separately on the right: red for positive counts, no badge for zero or unknown. Only rendered English Inbox folder labels and counts are used. No private Outlook APIs or message bodies are used for counts. Actual update speed also depends on Outlook and Chromium rendering.
- The bottom status now reports `Web check: ok · Inbox rows: 2 · Ads hidden: 2` (example), or a diagnostic state such as `folder-not-found`, `badge-unrecognized`, `conflicting-counts`, `script-error`, or `no-script-result`. If a count or ad still fails, send a screenshot of the status bar (no passwords, cookies, DOM dump or tokens needed). An ad count is the number of matched hidden elements, not a guarantee of all ads removed.
- Unopened/unloaded mailboxes, collapsed folder panes, calendar pages, background throttling, non-English labels and Outlook markup changes can prevent web counts. An absent badge can mean zero or unknown; check the tooltip. For reliable counts across unopened accounts, optionally enter the exact Graph username, connect it in the advanced manager and keep that manager running. The email association is manual, not identity verification. Counts cover the Inbox, not all folders.
- The blocker still blocks known ad network requests. Version 3.2 additionally targets the visible first-party banner only when the explicit Ad marker, Microsoft Outlook sender, and Upgrade Your Account heading occur together, plus the right-hand anti-ad-block notice only when both its distinctive text and rail geometry match. It uses reversible inline CSSOM hiding rather than injecting a stylesheet; it does not delete messages, modify mailbox data, or grant premium subscriptions. Empty space may persist depending on Outlook layout. Disable blocking in Settings and refresh if something is hidden incorrectly. Outlook may change its markup at any time.
- Web count checks do not provide new background email notifications by themselves; the existing Graph companion supplies cross-account sync and notifications.

## AI and advanced features

All ten v2 features remain available in the companion. See `V2-Advanced-Guide.md` for detailed controls, Microsoft setup, attachment/calendar/contact limits and Ollama privacy configuration. It describes the v2 UI, so ignore its old launch/EXE instructions and historical test counts. AI inference is optional: install Ollama, disable its cloud features, download a local model and enter its model name in the advanced manager. The default extract is not generative AI. Email is not sent automatically to an AI provider. Sorting only groups the local loaded mail view; it does not move messages on the server.

## Windows scripts

- `Install-Outlook-Hub.bat`: setup dependencies, create Start menu shortcut, launch.
- `Start-Outlook-Hub.bat`: run or install missing dependencies.
- `Refresh-Windows-Icon.bat`: update the existing shortcut icon without reinstalling dependencies.
- `Demo-Outlook-Hub.bat`: offline fictional profile preview.
- `Build-Windows-EXE.bat`: optional PyInstaller build; outputs `dist\OutlookHub3\OutlookHub3.exe`. Keep the full `dist\OutlookHub3` folder together because Qt requires supporting resources and subprocesses. This is an unsigned local build; no compiled EXE is included and the build has not been tested on Windows.
- `Uninstall-Shortcuts.bat`: remove the v3 Start menu shortcut and Windows Run entry; does not delete your mail, account data, or the program files. Close the app before deleting its program folder. Do not delete your old v2 program folder if you still use it.

## Security and account isolation

Qt WebEngine provides a named browser profile with separate persistent storage and cache directory per unique UUID. Outlook mailboxes warm up by default at startup unless the preload preference is disabled. Each retains its session as allowed by Microsoft and organizational policy. No passwords are collected by the app itself. Browser session cookies may be persisted on disk, including session cookies, to support fast switching. This web profile storage is sensitive; the app does not apply its own DPAPI encryption to it. Keep your Windows account protected, do not copy/share profile folders, and use device encryption where appropriate. The Graph token cache separately uses DPAPI as in v2. No app telemetry is implemented; Outlook and Chromium web features may make their own network requests. Top-level navigation permits HTTPS sites (including third-party sign-in redirects); verify the displayed domain before entering credentials. Certificate errors are rejected. HTTP pages are not embedded, arbitrary file/custom protocols are blocked, and web content cannot access local file URLs through local-content settings. The app never disables Chromium's sandbox. Don't run with administrative privileges or disable antivirus protections.

`%LOCALAPPDATA%\OutlookHub\workspace-v3.json` stores labels, optional email addresses, colors, account order, and preferences. `web-profiles-v3\<UUID>` contains browser cookies, storage and cache. Temporary `badges-*.json` snapshots contain Graph usernames and unread counts only; they are removed on normal exit and expire when stale. A crash can leave stale snapshot files on disk; delete them when the app is closed. Other v2 files include settings and DPAPI-encrypted tokens. Removing a workspace account only removes its sidebar entry. It does not delete mail, revoke Graph tokens, or erase local browser data. To remove local browser data, sign out of Outlook in that profile, remove its sidebar entry, exit the app, then delete the UUID folder shown in the remove dialog. Remove the Graph account separately via the advanced manager. To remove all local profiles, close all versions first and delete `web-profiles-v3` and `workspace-v3.json`; this removes all v3 web sessions, not server mail. Do not delete v2 token files unless you also want to remove its cached Graph logins.

## Known limits and testing

- See TEST-RESULTS.txt for current offline test counts. The new regression tests exercise the actual badge rendering logic using lightweight mock widgets, not Qt rendering. Python syntax compilation passed. See `TEST-RESULTS.txt`. The prior companion smoke test was in 3.0, not rerun for this release.
- **Qt WebEngine is unavailable in this development environment.** The new Qt shell was syntax-checked but not launched or visually tested. Actual profile cookie isolation, drag/drop, web navigation, downloads, tray and Windows startup still need verification. The app is a source-code beta, not a production-ready release.
- Real Microsoft sign-in, Outlook rendering, MFA/passkeys, corporate conditional access, Graph reads/writes, notifications, Windows installation and the EXE build were not tested. Embedded Chromium can be rejected by a provider or organizational policy. If it is blocked, use Browser to open regular Outlook (that browser has its own session) or use the Graph companion. Do not attempt to circumvent restrictions.
- Outlook URLs can change. The sidebar links use public Outlook personal and Microsoft 365 cloud entry points. No on-premises Exchange or sovereign-cloud support.
- There is no hardcoded account cap, but memory, CPU and Graph rate limits constrain scale. Right-click to unload inactive web views; the profile persists. Active views are kept open until unloaded. Active web views are sampled every second and other loaded views every three seconds, subject to Chromium throttling; unopened or unloaded views are not fetched.
- The advanced manager keeps v2's limits: latest 50 Inbox messages per account per polling cycle, loaded-mail search, calendar/contact limits and optional local AI. Notifications may miss messages in large bursts or while the app is not running. Counts are last successful snapshots, not live push.

### Verify the 3.7 update on Windows

First run the offline demo. Create two groups, drag accounts within a group and across groups (including an empty and collapsed group), rename and reorder groups, delete one and verify accounts return to Ungrouped. Restart the normal workspace to verify order and collapse state persist; add a noncritical Gmail account, verify the correct Google identity in its isolated browser window and reopen it. Confirm no Gmail unread count is shown. After startup, allow the staggered Outlook mailbox warm-up to complete. Switch rapidly between the accounts in your recording; a known count should not disappear simply because the selected account changes. A red count may be last known; hover to check freshness. Test sign-in and background counts on Windows. Then verify search (including no results), clear search, drag to reorder, drag the sidebar divider, hide and reopen the sidebar, then restart and confirm the width, last mailbox and login persist. Open Settings and verify that the advanced manager launches. Open Inbox and manually mark a message unread, then read. Watch for a red count, then no badge when Outlook no longer shows an unread badge. Hover over the account for its count source; send a screenshot of the status bar if the display is still delayed. Confirm the sidebar badge is separated from the account label and ads remain hidden. The badge renderer is syntax-checked only; its Windows appearance is not yet verified.

### Test locally

Optional browser regression tests: install Playwright separately (`python -m pip install playwright`, `python -m playwright install chromium`) and run `python test_browser.py`. Not needed for normal operation. These tests use synthetic local HTML, not real Outlook.

After installing dependencies: `.venv\Scripts\python.exe -m unittest -v test_hub test_features test_workspace test_web_tools test_sidebar test_badge_stability test_groups` (from the program folder). Start with offline preview, then one noncritical test account, and only then add more. Confirm the account identity before sending/deleting mail or mapping a badge. Use the Windows taskbar to switch between the workspace and companion.

Official references: https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineCore/QWebEngineProfile.html ; https://doc.qt.io/qtforpython-6/deployment/deployment-pyinstaller.html ; https://learn.microsoft.com/en-us/graph/auth-register-app-v2 .
