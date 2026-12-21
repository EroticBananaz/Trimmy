; Inno Setup script for Trimmy-Setup-<version>.exe. Run through packaging/build.py,
; which passes the version and builds build/dist/Trimmy first.
; Installs for the current user only (no admin prompt), to %LOCALAPPDATA%\Programs\Trimmy.

#ifndef AppVersion
  #error Run packaging/build.py, which sets AppVersion
#endif

[Setup]
AppId={{03CFF61B-58F8-4B79-9785-FC750017DD2C}
AppName=Trimmy
AppVersion={#AppVersion}
AppVerName=Trimmy {#AppVersion}
AppPublisher=Tyler Morris
AppPublisherURL=https://github.com/EroticBananaz/Trimmy
AppSupportURL=https://github.com/EroticBananaz/Trimmy/issues
PrivilegesRequired=lowest
DefaultDirName={autopf}\Trimmy
DisableProgramGroupPage=yes
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=..\assets\trimmy.ico
UninstallDisplayIcon={app}\Trimmy.exe
UninstallDisplayName=Trimmy
OutputDir=..\build\out
OutputBaseFilename=Trimmy-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ChangesAssociations=yes

[Tasks]
Name: contextmenu; Description: "Add ""Edit with Trimmy"" to the right-click menu of video files"
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

[InstallDelete]
; files from an older version that this one no longer has
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\dist\Trimmy\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\build\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Trimmy"; Filename: "{app}\Trimmy.exe"
Name: "{autodesktop}\Trimmy"; Filename: "{app}\Trimmy.exe"; Tasks: desktopicon

[Registry]
; The same keys context_menu.ps1 writes, so this replaces a menu entry set up from source.
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\Trimmy"; ValueType: string; ValueName: ""; ValueData: "Edit with Trimmy"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\Trimmy"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Trimmy.exe"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\Trimmy\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Trimmy.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\Trimmy"; ValueType: none; Flags: deletekey; Tasks: not contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\Trimmy"; ValueType: string; ValueName: ""; ValueData: "Edit with Trimmy"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\Trimmy"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Trimmy.exe"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\Trimmy\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Trimmy.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\Trimmy"; ValueType: none; Flags: deletekey; Tasks: not contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\Trimmy"; ValueType: string; ValueName: ""; ValueData: "Edit with Trimmy"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\Trimmy"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Trimmy.exe"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\Trimmy\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Trimmy.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\Trimmy"; ValueType: none; Flags: deletekey; Tasks: not contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\Trimmy"; ValueType: string; ValueName: ""; ValueData: "Edit with Trimmy"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\Trimmy"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Trimmy.exe"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\Trimmy\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Trimmy.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\Trimmy"; ValueType: none; Flags: deletekey; Tasks: not contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\Trimmy"; ValueType: string; ValueName: ""; ValueData: "Edit with Trimmy"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\Trimmy"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Trimmy.exe"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\Trimmy\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Trimmy.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\Trimmy"; ValueType: none; Flags: deletekey; Tasks: not contextmenu

[Run]
Filename: "{app}\Trimmy.exe"; Description: "Start Trimmy"; Flags: nowait postinstall skipifsilent
