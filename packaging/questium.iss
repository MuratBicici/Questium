; iscc /DVersion=0.1.0 packaging\questium.iss   (after PyInstaller)
#ifndef Version
  #define Version "0.1.0"
#endif

[Setup]
AppId={{1782DB39-C5E2-4920-8600-DE2C64CFDEA1}
AppName=Questium
AppVersion={#Version}
AppPublisher=Murat Emre Biçici
DefaultDirName={autopf}\Questium
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=Questium-{#Version}-setup
SetupIconFile=questium.ico
UninstallDisplayIcon={app}\Questium.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Questium\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Questium"; Filename: "{app}\Questium.exe"

[Run]
Filename: "{app}\Questium.exe"; Description: "{cm:LaunchProgram,Questium}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\Questium.exe"; Parameters: "--quit"; RunOnceId: "Quit"; Flags: skipifdoesntexist

[UninstallDelete]
; The settings stay, the copies of the program icons go
Type: filesandordirs; Name: "{localappdata}\ium\questium\icons"
Type: files; Name: "{localappdata}\ium\modules\questium.json"

[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step = usPostUninstall then
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Questium');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\Questium.exe')) then
  begin
    Exec(ExpandConstant('{app}\Questium.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Sleep(1500);
  end;
  Result := '';
end;
