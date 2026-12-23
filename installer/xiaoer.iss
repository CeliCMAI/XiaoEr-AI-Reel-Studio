; Inno Setup 6 script. Built by installer\build.ps1, which prepares the {#Stage} folder first.
#ifndef Stage
  #error Run installer\build.ps1
#endif

#ifdef Test
  #define Id "{{0D4B6C0E-7E57-4E57-8E57-7E577E577E57}"
  #define App "XiaoEr TEST"
#else
  #define Id "{{6E0B7B0C-0C7E-4F0B-9C53-7A6D2E5B41F8}"
  #define App "XiaoEr AI Reel Studio"
#endif

[Setup]
AppId={#Id}
AppName={#App}
AppVersion={#Version}
AppPublisher=NEKOFLY
DefaultDirName={localappdata}\Programs\XiaoErStudio
DisableProgramGroupPage=yes
; per user: no administrator rights, and the studio can write its data next to the program
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#Stage}\xiaoer.ico
UninstallDisplayIcon={app}\xiaoer.ico
OutputDir={#Out}
OutputBaseFilename={#Name}
#ifdef Test
Compression=lzma2/fast
SolidCompression=no
#else
Compression=lzma2/max
SolidCompression=yes
#endif
LZMANumBlockThreads=2
CloseApplications=no

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; an update replaces the program completely; data and .env stay
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\frontend"
Type: filesandordirs; Name: "{app}\runtime"
; version 0.5.0 had these; the app window does their work now
Type: files; Name: "{autoprograms}\{#App}\XiaoEr with Telegram bot.lnk"
Type: files; Name: "{autoprograms}\{#App}\Stop XiaoEr.lnk"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Excludes: "\env.template,\data"; Flags: recursesubdirs ignoreversion
Source: "{#Stage}\data\fonts\*"; DestDir: "{app}\data\fonts"; Flags: ignoreversion uninsneveruninstall
Source: "{#Stage}\env.template"; DestDir: "{app}"; DestName: ".env"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{autoprograms}\{#App}\{#App}"; Filename: "{app}\XiaoEr.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\{#App}\Data folder"; Filename: "{app}\data"
Name: "{autoprograms}\{#App}\Uninstall XiaoEr"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#App}"; Filename: "{app}\XiaoEr.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\XiaoEr.exe"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#App}}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\XiaoEr.exe"; Parameters: "--quit"; Flags: waituntilterminated; RunOnceId: "QuitApp"
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\stop.ps1"""; Flags: runhidden waituntilterminated; RunOnceId: "StopStudio"

[UninstallDelete]
; compiled Python files made while running. Never data or .env: they hold the user's projects and keys.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\XiaoEr.exe')) then
    Exec(ExpandConstant('{app}\XiaoEr.exe'), '--quit', '', SW_SHOW, ewWaitUntilTerminated, Code);
  if FileExists(ExpandConstant('{app}\scripts\stop.ps1')) then
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\scripts\stop.ps1') + '"',
      '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and DirExists(ExpandConstant('{app}\data')) and not UninstallSilent then
    MsgBox('Your projects and settings were kept in:' + #13#10 + ExpandConstant('{app}') + #13#10 +
      'Delete that folder yourself if you do not need them.', mbInformation, MB_OK);
end;
