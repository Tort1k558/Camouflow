; The installer of CamouFlow for Windows. ISCC /DVersion=0.10.21 /DBuild=<folder CamouFlow> /DOut=<folder> camouflow.iss
; Profiles, proxies and settings live in the program folder. Nothing here may delete them.
#ifndef Icon
  #define Icon "..\logo.ico"
#endif
[Setup]
AppId={{8B0B0C63-6F0B-4C55-9F3B-CA0F10A5E1D2}
AppName=CamouFlow
AppVersion={#Version}
AppVerName=CamouFlow {#Version}
AppPublisher=CamouFlow
AppPublisherURL=https://camouflow.site
AppSupportURL=https://github.com/Tort1k558/Camouflow/issues
VersionInfoVersion={#Version}
DefaultDirName={code:DefaultFolder}
DisableProgramGroupPage=yes
DisableDirPage=no
DisableReadyPage=yes
DirExistsWarning=no
; No administrator: the program updates itself in its own folder.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=no
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\CamouFlow.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir={#Out}
OutputBaseFilename=CamouFlow-v{#Version}-setup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Messages]
en.SelectDirBrowseLabel=Click Next to go on. If you already use CamouFlow from an archive, choose its folder: your profiles will stay.
ru.SelectDirBrowseLabel=Нажмите «Далее». Если вы уже пользуетесь CamouFlow из архива, выберите его папку: профили останутся на месте.

[CustomMessages]
en.Running=CamouFlow is open. Close it together with its browsers and try again.
ru.Running=CamouFlow открыт. Закройте его вместе с браузерами и попробуйте ещё раз.
en.Kept=CamouFlow is removed. Your profiles, proxies and settings were kept in this folder:%n%n%1%n%nDelete it yourself if you do not need them.
ru.Kept=CamouFlow удалён. Ваши профили, прокси и настройки остались в папке:%n%n%1%n%nЕсли они не нужны, удалите её сами.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Build}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\CamouFlow"; Filename: "{app}\CamouFlow.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\CamouFlow"; Filename: "{app}\CamouFlow.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\CamouFlow.exe"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,CamouFlow}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Files that came with later updates are not in the list of the installer.
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\CamouFlow.exe"
; The previous version, which the program keeps after an update.
Type: filesandordirs; Name: "{app}\updates"

[Code]
var
  Found: String;
  FoundHigh, FoundLow: Cardinal;

{ Browser data and not the list: sign-ins of team profiles are on this computer too. }
function HasProfiles(Folder: String): Boolean;
var
  Row: TFindRec;
begin
  Result := False;
  if FindFirst(Folder + '\profiles\*', Row) then
  try
    repeat
      Result := ((Row.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) and (Row.Name <> '.') and (Row.Name <> '..');
    until Result or not FindNext(Row);
  finally
    FindClose(Row);
  end;
end;

{ A copy with profiles in it; of several copies the one used last. }
procedure Consider(Folder: String);
var
  Row: TFindRec;
begin
  if not FileExists(Folder + '\CamouFlow.exe') or not HasProfiles(Folder) then
    exit;
  if FindFirst(Folder + '\settings\*.json', Row) then
  try
    repeat
      if (Row.LastWriteTime.dwHighDateTime > FoundHigh) or ((Row.LastWriteTime.dwHighDateTime = FoundHigh) and (Row.LastWriteTime.dwLowDateTime > FoundLow)) then
      begin
        Found := Folder;
        FoundHigh := Row.LastWriteTime.dwHighDateTime;
        FoundLow := Row.LastWriteTime.dwLowDateTime;
      end;
    until not FindNext(Row);
  finally
    FindClose(Row);
  end;
end;

{ Windows unpacks CamouFlow-v0.10.20-windows.zip into CamouFlow-v0.10.20-windows\CamouFlow. }
procedure LookIn(Place: String);
var
  Row: TFindRec;
begin
  if FindFirst(Place + '\CamouFlow*', Row) then
  try
    repeat
      if (Row.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
      begin
        Consider(Place + '\' + Row.Name);
        Consider(Place + '\' + Row.Name + '\CamouFlow');
      end;
    until not FindNext(Row);
  finally
    FindClose(Row);
  end;
end;

function DefaultFolder(Param: String): String;
var
  Known, Place: String;
begin
  Result := ExpandConstant('{localappdata}\Programs\CamouFlow');
  { The program tells where the profiles of this person are. An archive that was used before is updated in its place. }
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Software\CamouFlow', 'Folder', Known) or not DirExists(Known + '\settings') then
  begin
    { Versions before 0.10.22 did not tell: look where archives are usually unpacked. }
    Place := ExpandConstant('{param:lookin|}');
    if Place <> '' then
      LookIn(Place)
    else
    begin
      LookIn(ExpandConstant('{%USERPROFILE}\Downloads'));
      LookIn(ExpandConstant('{userdesktop}'));
      LookIn(ExpandConstant('{userdocs}'));
      LookIn('C:');
      LookIn('D:');
    end;
    Known := Found;
  end;
  if (Known <> '') and SaveStringToFile(Known + '\setup-check.tmp', 'x', False) then
  begin
    DeleteFile(Known + '\setup-check.tmp');
    Result := Known;
  end;
end;

function Busy(Folder: String): Boolean;
var
  Stream: TFileStream;
begin
  Result := False;
  if not FileExists(Folder + '\CamouFlow.exe') then
    exit;
  try
    Stream := TFileStream.Create(Folder + '\CamouFlow.exe', fmOpenReadWrite or fmShareDenyNone);
    Stream.Free;
  except
    Result := True;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if Busy(ExpandConstant('{app}')) then
    Result := CustomMessage('Running');
end;

function InitializeUninstall(): Boolean;
begin
  Result := not Busy(ExpandConstant('{app}'));
  if not Result then
    SuppressibleMsgBox(CustomMessage('Running'), mbError, MB_OK, IDOK);
end;

{ Only if it starts this copy. }
procedure ForgetStart;
var
  Command: String;
begin
  if RegQueryStringValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'CamouFlow', Command) then
    if Pos(Lowercase(ExpandConstant('"{app}\CamouFlow.exe"')), Lowercase(Command)) = 1 then
      RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'CamouFlow');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    ForgetStart;
  if (CurUninstallStep = usPostUninstall) and DirExists(ExpandConstant('{app}\settings')) then
    SuppressibleMsgBox(FmtMessage(CustomMessage('Kept'), [ExpandConstant('{app}')]), mbInformation, MB_OK, IDOK);
end;