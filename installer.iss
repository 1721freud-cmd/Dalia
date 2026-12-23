#define MyAppName "Dalia"
#define MyAppVersion "1.2"
#define MyAppVersionInfo "1.2.0.0"
#define MyAppPublisher "Dalia"
#define MyAppExeName "Dalia.exe"
#define MyAppDescription "Effortless skin changer for League of Legends"
#define MyAppMutex "Local\RoseSingleInstance"

[Setup]
AppId={{7C0E5B1A-3D64-4F0B-9A52-D1A11AF10E01}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=installer
OutputBaseFilename=Dalia_Setup_{#MyAppVersion}
SetupIconFile=assets\icon.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallLogMode=overwrite
VersionInfoVersion={#MyAppVersionInfo}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppDescription}
VersionInfoProductName={#MyAppName}
AppMutex={#MyAppMutex}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked; OnlyBelowVersion: 6.1; Check: not IsAdminInstallMode

[Files]
Source: "dist\Dalia\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\icon.ico"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\icon.ico"
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: quicklaunchicon; IconFilename: "{app}\icon.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}} (as Administrator)"; Flags: nowait postinstall skipifsilent shellexec; Verb: runas

[UninstallRun]
Filename: "{app}\_internal\Pengu Loader\Pengu Loader.exe"; Parameters: "--uninstall --silent"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "DaliaPenguDeactivate"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}\injection\mods"
Type: dirifempty; Name: "{app}\injection\overlay"
; the uninstaller page, see _KeepUserData() in [Code] ([UninstallDelete] checks
; run at install time, not when the user answers)

[Code]
var
  KeepUserDataBox: TNewCheckBox;

function _UserDataFolder(): String;
begin
  Result := ExpandConstant('{localappdata}\Rose');
end;

function _KeepUserData(): Boolean;
begin
  Result := (KeepUserDataBox <> nil) and KeepUserDataBox.Checked;
end;

procedure InitializeUninstallProgressForm();
var
  Page: TNewNotebookPage;
  IntroText: TNewStaticText;
  UninstallButton: TNewButton;
  SavedPageName, SavedPageDescription: String;
  SavedCancelEnabled: Boolean;
  SavedCancelModalResult: Integer;
  SavedCancelLeft: Integer;
  Top0, Left0, Width0: Integer;
begin
  if UninstallSilent then
    Exit;

  Top0 := UninstallProgressForm.StatusLabel.Top;
  Left0 := UninstallProgressForm.StatusLabel.Left;
  Width0 := UninstallProgressForm.StatusLabel.Width;

  SavedPageName := UninstallProgressForm.PageNameLabel.Caption;
  SavedPageDescription := UninstallProgressForm.PageDescriptionLabel.Caption;
  SavedCancelEnabled := UninstallProgressForm.CancelButton.Enabled;
  SavedCancelModalResult := UninstallProgressForm.CancelButton.ModalResult;

  Page := TNewNotebookPage.Create(UninstallProgressForm);
  Page.Notebook := UninstallProgressForm.InnerNotebook;
  Page.Parent := UninstallProgressForm.InnerNotebook;
  Page.Align := alClient;
  UninstallProgressForm.InnerNotebook.ActivePage := Page;

  IntroText := TNewStaticText.Create(UninstallProgressForm);
  IntroText.Parent := Page;
  IntroText.Left := Left0;
  IntroText.Top := Top0;
  IntroText.Width := Width0;
  IntroText.Height := ScaleY(36);
  IntroText.AutoSize := False;
  IntroText.ShowAccelChar := False;
  IntroText.Caption := 'Your settings, skin history and downloaded skins are kept unless you untick this.';

  KeepUserDataBox := TNewCheckBox.Create(UninstallProgressForm);
  KeepUserDataBox.Parent := Page;
  KeepUserDataBox.Left := Left0;
  KeepUserDataBox.Top := Top0 + ScaleY(48);
  KeepUserDataBox.Width := Width0;
  KeepUserDataBox.Caption := 'Keep my data in ' + _UserDataFolder();
  KeepUserDataBox.Checked := True;

  UninstallButton := TNewButton.Create(UninstallProgressForm);
  UninstallButton.Parent := UninstallProgressForm;
  UninstallButton.Width := UninstallProgressForm.CancelButton.Width;
  UninstallButton.Height := UninstallProgressForm.CancelButton.Height;
  UninstallButton.Left := UninstallProgressForm.CancelButton.Left;
  UninstallButton.Top := UninstallProgressForm.CancelButton.Top;
  UninstallButton.Caption := 'Uninstall';
  UninstallButton.ModalResult := mrOK;
  UninstallButton.TabOrder := UninstallProgressForm.CancelButton.TabOrder;

  SavedCancelLeft := UninstallProgressForm.CancelButton.Left;
  UninstallProgressForm.CancelButton.Left :=
    SavedCancelLeft - UninstallButton.Width - ScaleX(10);
  UninstallProgressForm.CancelButton.TabOrder := UninstallButton.TabOrder + 1;

  UninstallProgressForm.PageNameLabel.Caption := 'Uninstall {#MyAppName}';
  UninstallProgressForm.PageDescriptionLabel.Caption :=
    'Tick the data you want to keep, then continue.';
  UninstallProgressForm.CancelButton.Enabled := True;
  UninstallProgressForm.CancelButton.ModalResult := mrCancel;

  if UninstallProgressForm.ShowModal = mrCancel then
    Abort;

  UninstallButton.Visible := False;
  UninstallProgressForm.PageNameLabel.Caption := SavedPageName;
  UninstallProgressForm.PageDescriptionLabel.Caption := SavedPageDescription;
  UninstallProgressForm.CancelButton.Enabled := SavedCancelEnabled;
  UninstallProgressForm.CancelButton.ModalResult := SavedCancelModalResult;
  UninstallProgressForm.CancelButton.Left := SavedCancelLeft;
end;

function _IsLeagueRunning(): Boolean;
var
  WbemLocator, WMIService, Processes: Variant;
begin
  Result := False;
  try
    WbemLocator := CreateOleObject('WbemScripting.SWbemLocator');
    WMIService := WbemLocator.ConnectServer('localhost', 'root\CIMV2');
    Processes := WMIService.ExecQuery(
      'SELECT Name FROM Win32_Process WHERE ' +
      'Name="LeagueClient.exe" OR ' +
      'Name="LeagueClientUx.exe" OR ' +
      'Name="LeagueClientUxRender.exe" OR ' +
      'Name="League of Legends.exe"'
    );
    Result := (Processes.Count > 0);
  except
    Result := False;
  end;
end;

function InitializeUninstall(): Boolean;
var
  DaliaRunning: Boolean;
  LeagueRunning: Boolean;
begin
  DaliaRunning := CheckForMutexes('{#MyAppMutex}');
  LeagueRunning := _IsLeagueRunning();

  if DaliaRunning and LeagueRunning then
  begin
    MsgBox(
      '{#MyAppName} and League of Legends are both currently running.'#13#10 +
      'Please close both applications and try uninstalling again.',
      mbCriticalError,
      MB_OK
    );
    Result := False;
    exit;
  end;

  if DaliaRunning then
  begin
    MsgBox(
      '{#MyAppName} is currently running.'#13#10 +
      'Please close it completely (including the tray) and try uninstalling again.',
      mbCriticalError,
      MB_OK
    );
    Result := False;
    exit;
  end;

  if LeagueRunning then
  begin
    MsgBox(
      'League of Legends is currently running.'#13#10 +
      'Please close League of Legends and try uninstalling again.',
      mbCriticalError,
      MB_OK
    );
    Result := False;
    exit;
  end;

  Result := True;
end;

const
  ProfileListKey = 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList';
  SystemDrivePrefix = '%SystemDrive%';

function _PenguCoreFromCommand(const Command: string): string;
var
  Rest: string;
  Launcher: string;
  EntryPoint: string;
  QuotePos: Integer;
begin
  Result := '';
  QuotePos := Pos('"', Command);
  if QuotePos = 0 then
    exit;
  Launcher := Trim(Copy(Command, 1, QuotePos - 1));
  if (CompareText(Launcher, 'rundll32') <> 0) and
     (CompareText(Launcher, 'rundll32.exe') <> 0) then
    exit;
  Rest := Copy(Command, QuotePos + 1, Length(Command));
  QuotePos := Pos('"', Rest);
  if QuotePos = 0 then
    exit;
  EntryPoint := Trim(Copy(Rest, QuotePos + 1, Length(Rest)));
  if Copy(EntryPoint, 1, 1) <> ',' then
    exit;
  if Trim(Copy(EntryPoint, 2, Length(EntryPoint))) = '#6000' then
    Result := Copy(Rest, 1, QuotePos - 1);
end;

function _IsDaliaPenguCore(const DllPath: string): Boolean;
var
  Profiles: TArrayOfString;
  ProfileDir: string;
  I: Integer;
begin
  Result :=
    (CompareText(DllPath, ExpandConstant('{app}\_internal\Pengu Loader\core.dll')) = 0) or
    (CompareText(DllPath, ExpandConstant('{autopf}\{#MyAppName}\_internal\Pengu Loader\core.dll')) = 0) or
    (CompareText(DllPath, _UserDataFolder() + '\Pengu Loader Dalia\core.dll') = 0);
  if Result then
    exit;

  if not RegGetSubkeyNames(HKLM64, ProfileListKey, Profiles) then
    exit;
  for I := 0 to GetArrayLength(Profiles) - 1 do
  begin
    if RegQueryStringValue(HKLM64, ProfileListKey + '\' + Profiles[I], 'ProfileImagePath', ProfileDir) then
    begin
      if CompareText(Copy(ProfileDir, 1, Length(SystemDrivePrefix)), SystemDrivePrefix) = 0 then
        ProfileDir := GetEnv('SystemDrive') + Copy(ProfileDir, Length(SystemDrivePrefix) + 1, Length(ProfileDir));
      if (ProfileDir <> '') and
         (CompareText(DllPath, AddBackslash(ProfileDir) + 'AppData\Local\Rose\Pengu Loader Dalia\core.dll') = 0) then
      begin
        Result := True;
        exit;
      end;
    end;
  end;
end;

procedure _RemoveDaliaPenguStartupValues(const RootKey: Integer; const SubKey: string);
var
  Names: TArrayOfString;
  I: Integer;
  Val: string;
  DllPath: string;
begin
  if not RegGetValueNames(RootKey, SubKey, Names) then
    exit;

  for I := 0 to GetArrayLength(Names) - 1 do
  begin
    if RegQueryStringValue(RootKey, SubKey, Names[I], Val) then
    begin
      DllPath := _PenguCoreFromCommand(Val);
      if (DllPath <> '') and _IsDaliaPenguCore(DllPath) then
        RegDeleteValue(RootKey, SubKey, Names[I]);
    end;
  end;
end;

const
  RunKey      = 'Software\Microsoft\Windows\CurrentVersion\Run';
  RunOnceKey  = 'Software\Microsoft\Windows\CurrentVersion\RunOnce';
  RunKey6432  = 'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run';
  RunOnce6432 = 'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\RunOnce';

procedure _CleanupStartupRegistry();
begin
  _RemoveDaliaPenguStartupValues(HKCU, RunKey);
  _RemoveDaliaPenguStartupValues(HKLM, RunKey);
  _RemoveDaliaPenguStartupValues(HKCU, RunOnceKey);
  _RemoveDaliaPenguStartupValues(HKLM, RunOnceKey);

  _RemoveDaliaPenguStartupValues(HKCU, RunKey6432);
  _RemoveDaliaPenguStartupValues(HKLM, RunKey6432);
  _RemoveDaliaPenguStartupValues(HKCU, RunOnce6432);
  _RemoveDaliaPenguStartupValues(HKLM, RunOnce6432);
end;

const
  IfeoKey = 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\LeagueClientUx.exe';

procedure _RemoveDaliaPenguIfeo(const OnlyIfMissing: Boolean);
var
  Debugger: string;
  DllPath: string;
begin
  if not RegQueryStringValue(HKLM64, IfeoKey, 'Debugger', Debugger) then
    exit;
  DllPath := _PenguCoreFromCommand(Debugger);
  if (DllPath <> '') and
     ((not FileExists(DllPath)) or ((not OnlyIfMissing) and _IsDaliaPenguCore(DllPath))) then
    RegDeleteValue(HKLM64, IfeoKey, 'Debugger');
end;

procedure _RemoveDaliaAutostartTask();
var
  Scheduler: Variant;
  Folder: Variant;
  Task: Variant;
  Actions: Variant;
  Action: Variant;
  Arguments: Variant;
  ActionPath: string;
  ActionArguments: string;
begin
  try
    Scheduler := CreateOleObject('Schedule.Service');
    Scheduler.Connect();
    Folder := Scheduler.GetFolder('\');
    Task := Folder.GetTask('{#MyAppName}');
    Actions := Task.Definition.Actions;
    if Actions.Count <> 1 then
      exit;
    Action := Actions.Item(1);
    ActionPath := Action.Path;
    Arguments := Action.Arguments;
    if not (VarIsNull(Arguments) or VarIsEmpty(Arguments)) then
      ActionArguments := Arguments;
    if (CompareText(RemoveQuotes(Trim(ActionPath)), ExpandConstant('{app}\{#MyAppExeName}')) = 0) and
       (Trim(ActionArguments) = '') then
      Folder.DeleteTask('{#MyAppName}', 0);
  except
    Log('Could not read or remove the Dalia startup task: ' + GetExceptionMessage);
  end;
end;

const
  LegacyUninstallKey = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{#MyAppName}';

procedure _CleanupLegacyUninstallEntry();
var
  InstallLocation: string;
  DisplayName: string;
  Publisher: string;
begin
  if RegQueryStringValue(HKLM, LegacyUninstallKey, 'InstallLocation', InstallLocation) and
     RegQueryStringValue(HKLM, LegacyUninstallKey, 'DisplayName', DisplayName) and
     RegQueryStringValue(HKLM, LegacyUninstallKey, 'Publisher', Publisher) and
     (CompareText(AddBackslash(InstallLocation), AddBackslash(ExpandConstant('{app}'))) = 0) and
     (DisplayName = '{#MyAppName}') and (Publisher = '{#MyAppPublisher}') then
  begin
    RegDeleteKeyIncludingSubkeys(HKLM, LegacyUninstallKey);
  end;
end;

procedure _DeleteLocalAppDataDalia();
begin
  DelTree(_UserDataFolder(), True, True, True);
end;

const
  DirectoryAttribute = $10;
  ReparsePointAttribute = $400;
  UpdateMarkerName = '.dalia-update-workspace';
  UpdateMarkerVersion = 'dalia-update-v1';

function _GetFileAttributes(const FileName: string): Cardinal;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function _IsPlainDirectoryPath(Directory: string): Boolean;
var
  Attributes: Cardinal;
  Parent: string;
begin
  Result := False;
  while Directory <> '' do
  begin
    Attributes := _GetFileAttributes(Directory);
    if (Attributes and (DirectoryAttribute or ReparsePointAttribute)) <> DirectoryAttribute then
      exit;
    Parent := ExtractFileDir(Directory);
    if Parent = Directory then
      break;
    Directory := Parent;
  end;
  Result := True;
end;

procedure _RemoveDaliaUpdateWorkspace();
var
  Workspace, Marker, Name, EntryPath: string;
  Contents: AnsiString;
  MarkerSize: Integer;
  Entry: TFindRec;
  Files, Folders: TStringList;
  I: Integer;
begin
  Workspace := ExpandConstant('{app}') + '.update';
  if CompareText(Workspace, ExpandConstant('{autopf}\{#MyAppName}.update')) <> 0 then
    exit;
  if not _IsPlainDirectoryPath(Workspace) then
    exit;
  Marker := AddBackslash(Workspace) + UpdateMarkerName;
  if (_GetFileAttributes(Marker) and (DirectoryAttribute or ReparsePointAttribute)) <> 0 then
    exit;
  if not FileSize(Marker, MarkerSize) or (MarkerSize <> Length(UpdateMarkerVersion)) then
    exit;
  if not LoadStringFromFile(Marker, Contents) or (Contents <> UpdateMarkerVersion) then
    exit;

  Files := TStringList.Create;
  Folders := TStringList.Create;
  try
    if not FindFirst(AddBackslash(Workspace) + '*', Entry) then
      exit;
    try
      repeat
        Name := LowerCase(Entry.Name);
        if (Name <> '.') and (Name <> '..') then
        begin
          if (Entry.Attributes and ReparsePointAttribute) <> 0 then
            exit;
          EntryPath := AddBackslash(Workspace) + Entry.Name;
          if (Entry.Attributes and DirectoryAttribute) <> 0 then
          begin
            if (Name <> 'staging') and (Name <> 'previous') and (Name <> 'failed') then
              exit;
            Folders.Add(EntryPath);
          end
          else if Name <> UpdateMarkerName then
          begin
            if Pos('|' + Name + '|', '|apply.ps1|recover-dalia.cmd|plan.json|update.log|ready|package.zip|package.zip.part|') = 0 then
              exit;
            Files.Add(EntryPath);
          end;
        end;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;

    for I := 0 to Folders.Count - 1 do
      if not RemoveDir(Folders[I]) then
      begin
        Log('Kept the Dalia update workspace with its recovery snapshot: ' + Workspace);
        exit;
      end;
    for I := 0 to Files.Count - 1 do
      if not DeleteFile(Files[I]) then
        exit;
    if DeleteFile(Marker) then
      RemoveDir(Workspace);
  finally
    Folders.Free;
    Files.Free;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    _CleanupStartupRegistry();
    _RemoveDaliaAutostartTask();
    _CleanupLegacyUninstallEntry();
  end;

  if CurUninstallStep = usPostUninstall then
  begin
    if not _KeepUserData then
      _DeleteLocalAppDataDalia();
    RemoveDir(ExpandConstant('{app}'));
    _RemoveDaliaPenguIfeo(False);
    _RemoveDaliaUpdateWorkspace();
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    _RemoveDaliaPenguIfeo(True);

    _CleanupLegacyUninstallEntry();
  end;
end;
