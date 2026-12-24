; Installs Caret for the current user only, so it needs no administrator rights. Built by build.ps1.
[Setup]
AppId={{6B1D0C52-7C1E-4F0B-9A55-2E6C8E0C4A17}
AppName=Caret
AppVersion={#Version}
AppPublisher=Anupam Patil
AppPublisherURL=https://github.com/anupampatil44/computer_use_model_playground
DefaultDirName={localappdata}\Programs\Caret
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
WizardStyle=modern
SetupIconFile=..\src\caret\web\caret.ico
UninstallDisplayIcon={app}\Caret.exe
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=Caret-Setup-{#Version}
SourceDir=.
Compression=lzma2
SolidCompression=yes
CloseApplications=no

[Tasks]
Name: startup; Description: "Start Caret with Windows"; Flags: unchecked
Name: desktopicon; Description: "Add a desktop shortcut"; Flags: unchecked

[InstallDelete]
; An older version's files, which the new one may not have.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Caret\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Caret"; Filename: "{app}\Caret.exe"
Name: "{autodesktop}\Caret"; Filename: "{app}\Caret.exe"; Tasks: desktopicon

[Registry]
; The same value the switch in Caret's settings uses.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Caret"; ValueData: """{app}\Caret.exe"" --hidden"; Tasks: startup

[Run]
Filename: "{app}\Caret.exe"; Description: "Open Caret"; Flags: nowait postinstall skipifsilent

[Code]
const RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure CloseCaret;
var Code: Integer;
begin
  { shortcut: this stops a running task too, add a polite quit if people update in the middle of one. }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Caret.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseCaret;
  Result := '';
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var Value, Data: String; Code: Integer;
begin
  if Step = usUninstall then begin
    CloseCaret;
    { Only this copy's entry. Someone may also run Caret from source. }
    if RegQueryStringValue(HKCU, RunKey, 'Caret', Value) and (Pos(Lowercase(ExpandConstant('{app}\')), Lowercase(Value)) > 0) then
      RegDeleteValue(HKCU, RunKey, 'Caret');
  end;
  if Step = usPostUninstall then begin
    Data := ExpandConstant('{localappdata}\Caret');
    { A silent uninstall keeps it all, so nothing is lost without a person agreeing. }
    if DirExists(Data) and not UninstallSilent and (MsgBox('Also delete the downloaded AI models, your settings, notes and history?' + #13#10#13#10 + Data,
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then begin
      DelTree(Data, True, True, True);
      { The Hugging Face token, if there is one. The name is NAME in account.py. }
      Exec(ExpandConstant('{sys}\cmdkey.exe'), '/delete:Caret/huggingface', '', SW_HIDE, ewWaitUntilTerminated, Code);
    end;
  end;
end;
