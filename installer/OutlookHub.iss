#ifndef AppVersion
#define AppVersion "1.0.1"
#endif
[Setup]
AppId=OutlookHub.Desktop
AppName=Outlook Hub
AppVersion={#AppVersion}
AppPublisher=Outlook Hub
AppPublisherURL=https://outlook-hub.ohub.workers.dev/
DefaultDirName={localappdata}\Programs\Outlook Hub
DefaultGroupName=Outlook Hub
PrivilegesRequired=lowest
OutputDir=..\installer-output
OutputBaseFilename=OutlookHub-Setup-{#AppVersion}
SetupIconFile=..\outlookhub.ico
UninstallDisplayIcon={app}\OutlookHub.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\build\shell.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: files; Name: "{userprograms}\Outlook Hub 3.0.lnk"

[Icons]
Name: "{autoprograms}\Outlook Hub"; Filename: "{app}\OutlookHub.exe"; IconFilename: "{app}\OutlookHub.exe"
Name: "{autodesktop}\Outlook Hub"; Filename: "{app}\OutlookHub.exe"; Tasks: desktopicon; IconFilename: "{app}\OutlookHub.exe"

[Run]
Filename: "{app}\OutlookHub.exe"; Description: "Launch Outlook Hub"; Flags: nowait postinstall skipifsilent
