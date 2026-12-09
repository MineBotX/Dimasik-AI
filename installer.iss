; Single-file Windows installer for the complete packaged Dimasik application.
#define AppName "Димасик"
#define AppVersion "1.0.0"
#define AppPublisher "MineBotX"
#define AppExe "Dimasik.exe"

[Setup]
AppId={{C4C9C7F0-4A6D-4F14-A7A8-4E8F12D2A611}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\Dimasik
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64
OutputDir=dist-installer
OutputBaseFilename=Dimasik-Setup-x64
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
SetupLogging=yes
CloseApplications=force
RestartApplications=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные задачи:"; Flags: checkedonce

[Files]
Source: "package\Dimasik\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Димасик"; Filename: "{app}\Dimasik.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Димасик"; Filename: "{app}\Dimasik.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Dimasik.exe"; Description: "Запустить Димасика"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal\__pycache__"
