[Setup]
AppId={#TramaAppId}
AppName=Trama
AppVersion={#TramaVersion}
AppPublisher=Trama
AppPublisherURL=https://tramastat.org/
AppUpdatesURL=https://github.com/realfulvio/Trama/releases
DefaultDirName={localappdata}\Programs\Trama
DefaultGroupName=Trama
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#PayloadDir}\assets\trama.ico
UninstallDisplayIcon={app}\Trama.exe
VersionInfoVersion={#TramaVersion}
OutputDir={#OutputFolder}
OutputBaseFilename={#SetupName}
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Trama"; Filename: "{app}\Trama.exe"; WorkingDir: "{app}"

[Registry]
Root: HKCU; Subkey: "Software\Classes\Trama.Project"; ValueType: string; ValueData: "Trama project"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Trama.Project\DefaultIcon"; ValueType: string; ValueData: "{app}\Trama.exe,0"
Root: HKCU; Subkey: "Software\Classes\Trama.Project\shell\open\command"; ValueType: string; ValueData: """{app}\Trama.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.alab\OpenWithProgids"; ValueName: "Trama.Project"; ValueType: string; ValueData: ""; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Trama.exe"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
