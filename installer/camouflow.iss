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
DefaultDirName={localappdata}\Programs\CamouFlow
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

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and DirExists(ExpandConstant('{app}\settings')) then
    SuppressibleMsgBox(FmtMessage(CustomMessage('Kept'), [ExpandConstant('{app}')]), mbInformation, MB_OK, IDOK);
end;