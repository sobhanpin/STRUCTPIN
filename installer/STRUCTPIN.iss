; Inno Setup 6 - STRUCTPIN installer (per-user install, no administrator rights needed).
; Build: python packaging/build.py --installer   or   ISCC.exe /DMyAppVersion=0.1.0 installer\STRUCTPIN.iss
; Input: dist\STRUCTPIN (PyInstaller output). Licence notice: packaging\NOTICE-installer.txt (UTF-8 with BOM).

#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif
#define MyAppName "STRUCTPIN"
#define MyAppPublisher "STRUCTPIN"
#define MyAppExeName "STRUCTPIN.exe"

[Setup]
; Fixed installer identity (upgrade and uninstall rely on it). Changing it installs side by side.
AppId={{8C8B72A1-2D19-4F13-9E72-8C8B72A12D19}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\STRUCTPIN
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=STRUCTPIN-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Per-user install by default; the user may choose an all-users install on the dialog.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#MyAppName} {#MyAppVersion}
UninstallDisplayIcon={app}\{#MyAppExeName}
InfoBeforeFile=..\packaging\NOTICE-installer.txt
VersionInfoVersion={#MyAppVersion}.0
VersionInfoProductName={#MyAppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\STRUCTPIN\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Only generated cache folders are removed; user project files stay where the user saved them.
Type: filesandordirs; Name: "{app}\__pycache__"
