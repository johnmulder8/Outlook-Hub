# Outlook Hub 4.1 — Windows mail workspace

A MultiMail-inspired, grouped Outlook and Gmail workspace. Outlook uses independent embedded browser profiles; Gmail uses separate Edge or Chrome browser windows. Independent prototype, not an official Microsoft, Google or MultiMail product.

## What's new in 4.1

- Unread counts can be obtained from explicit compact Inbox folder controls. A narrow icon-only row without an explicit count is not treated as zero.
- When Outlook removes the folder pane from its DOM, the app attempts to briefly expand it using a unique, explicitly labelled Outlook folder/navigation-pane toggle, then restores it after sampling or an eight-second timeout (subject to browser scheduling). Attempts are limited to once per minute per page. A trusted user click or key press cancels automatic restoration; a focused editor or modal blocks opening. If Outlook exposes no recognized toggle or count, the last verified value is retained as stale, or the value remains unavailable. The pane may briefly appear and may remain open if restoration cannot be safely confirmed. No visible-message-list counting, private APIs or credential access is used. For unsupported layouts, manually expand the Outlook folder pane.
- The first-party upgrade ad detector now handles the narrower left margin when the folder pane is collapsed. It still requires the explicit Ad label and exact Microsoft promotion text.
- Counts feed existing per-account, summary, taskbar and tray indicators. Windows/live Outlook behavior requires verification.

## What's new in 4.0

- Refreshed light and dark workspace design: envelope branding, version label, readable account/unread summary, compact group headers, provider subtitles, selection accent, paired add buttons, cleaner toolbar and preferences. Outlook's own web appearance remains controlled by Outlook.
- Live red unread badge on the Windows taskbar button and notification-area (system tray) icon. The native Windows taskbar overlay is reapplied after Explorer recreates the button. If native overlay setup fails, the app uses a badged window icon as a fallback. Windows decides whether the taskbar displays an overlay; small-icon mode and some taskbar configurations may hide it. A closed app or a pinned shortcut alone cannot show a live count.
- The desktop total uses the same available Outlook Inbox values as the sidebar, including last-known values. It includes accounts in collapsed groups and filtered-out accounts. Positive totals appear as 1–99 or `99+`; zero and unavailable-only totals use the plain envelope. Hover the tray icon for the exact known sum and stale/unavailable account counts. Gmail counts remain unavailable, not zero. An asterisk on the sidebar indicates an incomplete or last-known total. No count is written to disk.
- The Advanced Mail Manager button, auto-start checkbox, tray entry and managed Graph bridge are removed from the normal workspace. The old `auto_manager` preference is ignored. Legacy source and explicit `--manager` entry point are retained for backwards compatibility, but are no longer integrated with the workspace; legacy Graph unread fallback is not used by the normal app. Existing Graph data is not deleted. See `V2-Advanced-Guide.md` only if intentionally using the legacy tool separately.

## Upgrade from 3.x or 4.0 (keep existing accounts and sessions)

1. Fully exit Outlook Hub using its tray menu. If the separate legacy manager is running, exit it too. Close any separately running Gmail windows only if desired; these use their own profiles.
2. Optionally back up `%LOCALAPPDATA%\OutlookHub\workspace-v3.json` privately. Extract the ZIP and copy all files inside `OutlookHub-v3` into the existing program folder, replacing files. Keep `.venv` and all existing local application data. The internal `v3` directory and startup identifiers intentionally remain stable. Do not run two versions together.
3. Launch `Start-Outlook-Hub.bat`. The window title should say 4.1. No new third-party dependencies are needed. If launching a previously compiled EXE, rebuild with `Build-Windows-EXE.bat` or run the updated source instead. If a pinned shortcut points to an old installation, unpin and repin the refreshed shortcut (`Refresh-Windows-Icon.bat`).
4. Check Outlook Inbox counts. They update from loaded web views, not the total number of messages. Provider sign-in may still require MFA or reauthentication.

## Install from scratch

Windows 10/11 with 64-bit Python 3.12 (install from https://www.python.org/downloads/windows/ with launcher and Tcl/Tk). Extract into a permanent folder and run `Install-Outlook-Hub.bat`. Internet access is needed for first dependency installation. The installer creates a local `.venv` and Start menu shortcut. `Demo-Outlook-Hub.bat` opens an offline preview with three fictional accounts and sample counts 7 + 5 = 12 (Gmail unknown). It uses temporary workspace metadata and no real sign-ins. The normal workspace never uses these sample counts.

## Accounts and groups

- Click **+ Account** for a display name, optional email label, Outlook/Gmail provider, group and color. Outlook has an additional Personal or Work / school sign-in route. Existing provider and route are immutable to preserve profile identity. The email label is not an identity verification; confirm you are signed in to the intended account.
- Click **+ Group** to create a group. Click headers to expand/collapse; right-click to rename, reorder, delete or add an account. Drag accounts above/below other accounts to reorder, or onto any group header to append (even empty or collapsed). Removing a group moves its accounts to Ungrouped, not deleting them. Right-click an account to move it by menu.
- Search by name, email, provider or group; matching collapsed accounts become visible temporarily. Clear search to drag accounts. The summary includes all accounts regardless of filtering. Click the menu icon to toggle the sidebar or drag its divider to resize. Order, groups, collapse state and last active mailbox are saved.
- Outlook uses its own web UI to read, compose, search, organize, manage attachments, calendar and contacts. External Browser opens an ordinary browser; its session may differ. For Gmail, choose a Gmail account and open its dedicated browser; Mail/Calendar/Contacts open the corresponding Google service in the same profile. Gmail windows are independent and not preloaded. Google restricts authentication in embedded browsers: https://developers.google.com/identity/protocols/oauth2/native-app. Native Gmail integration and unread counts are not implemented.

## Settings and unread behavior

- Dark appearance, hide to system tray on close, Windows sign-in startup, experimental Outlook ad blocking, and background loading are available. Exit via the tray to stop background polling. If the app is minimized/hidden, the tray badge continues to update while loaded Outlook pages remain available.
- Active Outlook page sampled every second; loaded background pages every three seconds. Startup loading is staggered by three seconds when enabled; large numbers of accounts can use significant RAM. Right-click an Outlook account to unload its web view. Chromium/provider throttling can delay background updates; no forced reloads. The parser refuses to guess zero from ambiguous Inbox rows. Hover accounts for sync status. Counts are last-known until refreshed, or cleared on account sign-out/removal/unload as appropriate.
- The taskbar uses `ITaskbarList3::SetOverlayIcon` after `TaskbarButtonCreated` (Microsoft documentation: https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-itaskbarlist3-setoverlayicon). Tray icon uses a multi-resolution composed envelope; both cap visible counts at 99+ and remove the badge when no positive count is known. When Explorer restarts or a hidden taskbar window is restored, the overlay is reapplied. On systems not displaying native overlays, the tray is the reliable in-app indicator; actual Windows rendering requires live verification.
- The Outlook ad blocker remains experimental. Disable it and refresh if Outlook fails to render. The app does not bypass provider authentication or certificate errors.

## Privacy and data locations

Workspace metadata: `%LOCALAPPDATA%\OutlookHub\workspace-v3.json`. Outlook persistent profiles: `web-profiles-v3\<UUID>`. Gmail profiles: `gmail-profiles-v3\<UUID>` (browser recorded separately). These paths and profile IDs are unchanged. Removing an entry leaves local browser data and provider accounts intact; to erase a session, close the app/browser and deliberately remove only its profile after signing out. Never share profiles, credentials, cookies, token caches or local settings. The GitHub repository contains source only.

## Tests and packaging

`python -m unittest discover -p "test_*.py" -v` runs the offline tests. To run synthetic browser checks, install Playwright separately and supply `CHROMIUM_PATH` to an installed Chromium executable, then run `python test_browser.py`. `TEST-RESULTS.txt` records actual verification and limitations. Windows taskbar COM, Qt rendering, live Outlook/Gmail and EXE build require validation on Windows; the offline tests do not claim to test those live integrations.
