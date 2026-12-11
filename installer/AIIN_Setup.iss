; Inno Setup Script — Builds AIIN-Setup.exe (Click-to-Install Desktop App like Antigravity / VS Code)
#ifndef BuildDist
  #define BuildDist "..\dist\AIIN"
#endif

[Setup]
AppId={{8D6F3A21-4B9E-4C12-9A77-20260411A11B}
AppName=AIIN (AI Into Your Home)
AppVersion=2.1.0
AppPublisher=MOLAB PAKISTAN
AppPublisherURL=https://github.com/Seemab-Mehmood/AIIN
DefaultDirName={autopf}\AIIN
DefaultGroupName=AIIN by MOLAB PAKISTAN
AllowNoIcons=yes
OutputDir=..\dist
OutputBaseFilename=AIIN-Setup
SetupIconFile=..\frontend\assets\aiin.ico
UninstallDisplayIcon={app}\AIIN.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut for AIIN"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Files]
Source: "{#BuildDist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AIIN (AI Into Your Home)"; Filename: "{app}\AIIN.exe"; IconFilename: "{app}\AIIN.exe"
Name: "{group}\Uninstall AIIN"; Filename: "{uninstallexe}"
Name: "{autodesktop}\AIIN"; Filename: "{app}\AIIN.exe"; IconFilename: "{app}\AIIN.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AIIN.exe"; Description: "Launch AIIN now"; Flags: nowait postinstall skipifsilent
