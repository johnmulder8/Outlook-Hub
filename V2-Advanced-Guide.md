# Outlook Hub 2.0 — Windows multi-account mail manager

An upgraded desktop prototype for independently signed-in Outlook.com, Hotmail, Live and Microsoft 365 Exchange Online mailboxes. Not affiliated with Microsoft. This package contains source, a launcher, a Windows EXE build script and offline tests; it does not contain a prebuilt EXE.

## Install or upgrade

1. Extract the entire ZIP to a new folder you own. Keep v1 as a backup; don't run from inside the archive.
2. Install Python 3.11 or 3.12 for Windows from https://www.python.org/downloads/windows/ (include the Python launcher and Tcl/Tk). If already installed, skip this step.
3. Double-click `Start-Outlook-Hub.bat`. It creates an isolated `.venv` and installs dependencies from PyPI. Internet is required for setup. The new entry point is `app.py` (not the legacy `hub.py`).
4. The app starts with three fictional accounts. Try the toolbar, Settings and Bulk actions menus. In Mailbox > Simulate new demo email, test detection after the first successful sync. Demo data is in-memory only. No real email is sent or accessed in demo mode.
5. Optional: build an unsigned local EXE with `Build-Windows-EXE.bat` on Windows. The result is `dist\OutlookHub.exe`. Keep the chosen app path stable if you enable Windows startup. Do not disable antivirus protections to run it.

## Connect your real accounts

Uses Microsoft delegated OAuth browser login and Graph v1.0; no passwords or secrets collected by the app. Existing v1 token files are reused, but new permissions require consent.

1. In https://entra.microsoft.com/ sign in to an Entra tenant where you have permission to register apps. Open Identity > Applications > App registrations > New registration. Choose **Accounts in any organizational directory and personal Microsoft accounts** if you need both personal and work accounts.
2. Under Authentication > Add a platform > Mobile and desktop applications, add the exact redirect URI `http://localhost`. This is a public desktop client; no client secret is needed.
3. In API permissions > Add a permission > Microsoft Graph > Delegated permissions, add `User.Read`, `Mail.ReadWrite`, `Mail.Send`, `Calendars.ReadWrite`, `Contacts.ReadWrite`. Your organization may require administrator consent. Do not bypass its policy. These scopes cover all v2 features, including writes to mail, calendars and contacts; only grant them if appropriate.
4. From Overview, copy Application (client) ID. In Outlook Hub choose Connect Microsoft and enter the ID. Click + Add / sign in, choose the account in Microsoft's browser window, complete MFA and consent. Repeat for every account. If previously connected in v1, select the account again to grant the expanded scopes. You can remove a cached account from the app without deleting its mailbox.
5. Settings > Reconnect cached accounts on launch is opt-in. If enabled, the app attempts to reopen cached accounts using its remembered client ID. Expired sessions or organizational restrictions may require interactive sign-in again.

## New features and controls

| Feature | How to use |
| --- | --- |
| Automatic email synchronization | Enabled by default, every 120 seconds; Settings > Sync interval lets you choose 60–3600 seconds. Sync all refreshes all accounts. |
| New email notifications | Settings > New mail notifications; Windows toast shows aggregate new-message count, not subject or sender. Initial sync establishes a baseline without alerting on old mail. |
| Per-account unread count | Account sidebar shows Microsoft Graph Inbox unreadItemCount, not just the loaded page; '?' indicates a count that is not known. |
| Bulk organization | Ctrl/Shift-select rows, or Bulk actions > Select all visible; archive, move to Inbox or Deleted Items, mark read/unread. Confirm cross-account changes. Partial failures are reported. Permanent deletion is not supported. |
| Attachment downloads | Select exactly one email, click Attachments, choose a file and save to an explicit location. File attachments only, maximum 25 MB. No automatic opening. Use Outlook for unsupported attachments. |
| Calendar | Calendar toolbar, select account, view upcoming 30 days in UTC, add/edit/delete simple appointments. Existing attendee meetings, recurring and all-day events are view-only here. |
| Contacts | Contacts toolbar, select account, view/add/edit/delete default-folder contacts with simple name/email/business phone fields. Use Outlook for complex contact edits. |
| AI summary | Summarize selected email. Default is a non-AI offline extract; optional local Ollama generation requires setup below. |
| Automatic sorting | Each loaded message gets a local keyword-based category. Settings > Auto-sort by category groups the view. Edit sorting keywords to configure first-match rules. Does not move or modify messages on the server. |
| Dark mode | Dark / light toolbar or Settings > Dark mode. Main window colors and preference persist. Some native dialogs follow the OS appearance. |
| System tray and startup | Settings > Minimize to tray on close or Hide to system tray. Tray menu opens, syncs or exits. Launch at Windows sign-in registers/removes the current-user Run entry. Enable cached reconnect separately if you want live mail at sign-in. |

### AI summaries (optional)

1. Install Ollama for Windows from https://ollama.com/download/windows and download a supported local model, e.g. `ollama pull llama3.2`. Model size, availability and hardware requirements vary.
2. Disable Ollama Cloud (see https://docs.ollama.com/faq; e.g. set `OLLAMA_NO_CLOUD=1` and restart Ollama, or use the Cloud toggle). Keep Ollama bound to loopback. Use a downloaded local model, not a remote/cloud alias. The app cannot independently verify the server's cloud settings; follow your employer's data policy before sending work emails to any model.
3. Settings > Configure local AI model: enter the model name, such as `llama3.2`. Select an email and click Summarize; confirm processing. The app sends only up to 20,000 characters of the selected email body to `http://127.0.0.1:11434/api/generate`, never to a remote endpoint itself, with redirects and environment proxies disabled. Ollama may retain information according to its configuration. The output is read-only and not used to send, delete, or move mail. Verify all results against the source.
4. Clear the model name to return to the offline text extract. No AI runtime or model weights are bundled. Real inference was not tested here.

## Sync design and limitations

Polling runs sequentially for all signed-in accounts while the app is open or hidden in the tray. It pauses while a modal dialog or another operation is active. Each polling cycle checks the latest Inbox page (up to 50 messages per account), server unread counts, and the current folder view. Notifications detect newly seen messages with received dates later than the last successful baseline; bursts over 50 messages, out-of-order arrivals, and mail received while the app was closed may not generate complete notifications. Not a push or delta/full-mailbox sync engine. Older pages loaded manually can be reset during a sync. For very large account sets, use a longer interval. Graph rate limits and account errors are shown in Mailbox > Sync details; failed counts display '?'. A failed mailbox may temporarily retain older visible rows until refresh succeeds. Search covers loaded mail only. Load more retrieves further pages.

The Calendar view is limited to up to 500 events in the next 30 days and Contacts to 1,000 entries in the default contacts folder per account; the demo data is not subject to these live limits. Calendar edits are UTC; use Outlook for other calendar features. Attachment lists cap at 200. Downloaded files are not scanned by this app. Treat untrusted attachments carefully.

## Security and privacy

OAuth tokens cached using Windows DPAPI via MSAL Extensions, scoped to the current Windows user. Client ID and app preferences are saved in `%LOCALAPPDATA%\OutlookHub`; settings are not secrets. No real email bodies are saved by the app except files you deliberately download (and the optional local AI service's own behavior is separate). No telemetry implemented. Mail content is plain text, with no remote image loading. Mailbox access only via Microsoft's public cloud. Use a test mailbox first. The app is not a production-certified Outlook replacement and does not support on-premises Exchange, sovereign clouds, shared/delegated mailboxes, full-mailbox search, custom folder management, sending attachments, or server-side sorting rules.

## Testing

Run `py -3 -m unittest -v test_hub.py test_features.py` from the extracted directory (install requirements first, or use `.venv\Scripts\python.exe`). 22 tests passed in development, including demo counts, account isolation, bulk partial failure, attachment bytes, sorting, calendar/contact CRUD, request construction, and a mocked Ollama request. A Linux/Xvfb desktop smoke test passed for the initial demo inbox, new-message detection, counts, dark mode, category grouping and multiple selection. Windows notifications, tray, registry startup, real Microsoft sign-in and writes, real AI generation, and EXE packaging remain unverified. These features are implemented but should be checked on your own Windows PC before trusting production mail.

## Official documentation
- https://learn.microsoft.com/en-us/graph/auth-register-app-v2
- https://learn.microsoft.com/en-us/graph/permissions-reference
- https://learn.microsoft.com/en-us/graph/api/resources/mailfolder?view=graph-rest-1.0
- https://learn.microsoft.com/en-us/graph/api/attachment-get?view=graph-rest-1.0
- https://learn.microsoft.com/en-us/graph/api/user-list-calendarview?view=graph-rest-1.0
- https://learn.microsoft.com/en-us/windows/win32/setupapi/run-and-runonce-registry-keys
- https://docs.ollama.com/faq
