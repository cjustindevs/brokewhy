; Builds brokewhy-setup.exe with Inno Setup. It installs for the current user, so no administrator is needed.
[Setup]
AppName=brokewhy
AppVersion={#Version}
AppPublisher=Carl Justin Lumanglas
DefaultDirName={localappdata}\Programs\brokewhy
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ChangesEnvironment=yes
OutputDir=..\dist
OutputBaseFilename=brokewhy-setup
UninstallDisplayName=brokewhy
UninstallDisplayIcon={app}\brokewhy.exe
SetupIconFile=brokewhy.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "..\dist\brokewhy\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Tasks]
Name: "menu"; Description: "Add ""Scan with brokewhy"" when I right-click a folder"

[Registry]
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; Check: NeedsPath('{app}')
Root: HKCU; Subkey: "Software\Classes\Directory\shell\brokewhy"; ValueType: string; ValueData: "Scan with brokewhy"; Flags: uninsdeletekey; Tasks: menu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\brokewhy"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\brokewhy.exe"; Tasks: menu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\brokewhy\command"; ValueType: string; ValueData: """{app}\brokewhy.exe"" ""%1"""; Tasks: menu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\brokewhy"; ValueType: string; ValueData: "Scan with brokewhy"; Flags: uninsdeletekey; Tasks: menu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\brokewhy"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\brokewhy.exe"; Tasks: menu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\brokewhy\command"; ValueType: string; ValueData: """{app}\brokewhy.exe"" ""%V"""; Tasks: menu

[Code]
function NeedsPath(Dir: string): Boolean;
var Old: string;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', Old) then begin Result := True; exit; end;
  Result := Pos(';' + Uppercase(ExpandConstant(Dir)) + ';', ';' + Uppercase(Old) + ';') = 0;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var Old, Dir: string; P: Integer;
begin
  if Step <> usPostUninstall then exit;
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', Old) then exit;
  Dir := ';' + ExpandConstant('{app}');
  P := Pos(Uppercase(Dir), Uppercase(Old));
  if P > 0 then begin Delete(Old, P, Length(Dir)); RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Old); end;
end;
