[Setup]
AppId=LeonRiki.R-cut
AppName=R-cut
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\R-cut
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=R-cut-{#Version}-win-x64
SetupIconFile=..\build\studio.ico
UninstallDisplayIcon={app}\R-cut.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
[Files]
Source: "..\dist\app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{userprograms}\R-cut"; Filename: "{app}\R-cut.exe"
Name: "{userprograms}\R-cut 网页版"; Filename: "{app}\service\studio-service.exe"; Parameters: "--browser"; WorkingDir: "{app}"; IconFilename: "{app}\R-cut.exe"
[Run]
Filename: "{app}\R-cut.exe"; Flags: postinstall nowait skipifsilent; Description: "Launch R-cut"
