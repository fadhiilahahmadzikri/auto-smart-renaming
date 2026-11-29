; installer/installer.iss
; Compile with:
;   ISCC.exe /DAppVersion=0.3.0 /DAppVersion4=0.3.0.0 /DBuildDir=..\dist\asr installer\installer.iss
; Optional signing: add /DSign and /Sasrsign="<signtool command with $f>"

#ifndef AppVersion
  #error "Pass /DAppVersion=x.y.z"
#endif
#ifndef AppVersion4
  #error "Pass /DAppVersion4=x.y.z.0"
#endif
#ifndef BuildDir
  #define BuildDir "..\dist\asr"
#endif

#define AppName       "Auto Smart Renaming"
#define AppExeName    "asr.exe"
#define AppPublisher  "Fadhiilah Ahmad Zikri"
#define AppURL        "https://github.com/fadhiilahahmadzikri/auto-smart-renaming"
; The next definitions MUST equal the Python constants (enforced by tests/contract):
#define AppDataDir    "AutoSmartRenaming"
#define ShellKeyName  "AutoSmartRenaming"
#define ShellExtDll   "asr_shell_ext.dll"
#define ShellExtGuid  "D54A2A7B-7410-4D3E-9162-7A9C3F19B801"

[Setup]
AppId={{EDC2E149-1086-42A3-998B-227645D43B6D}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
VersionInfoVersion={#AppVersion4}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup

; --- install location & privileges (per-user by default, all-users on request)
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
UsePreviousAppDir=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19045

; --- output
OutputDir=..\dist\installer
OutputBaseFilename=AutoSmartRenaming-Setup-{#AppVersion}
SetupIconFile=assets\asr.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes

; --- behavior
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
LicenseFile=..\LICENSE

#ifdef Sign
SignTool=asrsign
SignedUninstaller=yes
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "shellmenu"; Description: "Add ""{#AppName}"" to the Explorer right-click menu (unlimited files)"; GroupDescription: "Integration:"
Name: "sendto";    Description: "Add to the ""Send to"" menu"; GroupDescription: "Integration:"

[InstallDelete]
; Onedir upgrades must not leave stale DLLs from the previous version behind.
Type: filesandordirs; Name: "{app}\_internal"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.shell_msix"
Type: filesandordirs; Name: "{app}\Assets"
Type: files; Name: "{app}\resources.pri"

[Files]
Source: "{#BuildDir}\*";               DestDir: "{app}";      Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\context.schema.json"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\context.sample.json"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\LICENSE";                  DestDir: "{app}";      Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{usersendto}\{#AppName}";   Filename: "{app}\{#AppExeName}"; Parameters: "--from-sendto"; Tasks: sendto

[Registry]
; Clean up legacy static verb from earlier versions so no duplicate entry appears.
Root: HKA; Subkey: "Software\Classes\*\shell\{#ShellKeyName}"; Flags: deletekey dontcreatekey
; Register native COM IContextMenu handler on AllFilesystemObjects (no 15-file limit).
Root: HKA; Subkey: "Software\Classes\CLSID\{{{#ShellExtGuid}}"; ValueType: string; ValueName: ""; ValueData: "{#AppName}"; Flags: uninsdeletekey; Tasks: shellmenu
Root: HKA; Subkey: "Software\Classes\CLSID\{{{#ShellExtGuid}}\InprocServer32"; ValueType: string; ValueName: ""; ValueData: "{app}\{#ShellExtDll}"; Tasks: shellmenu
Root: HKA; Subkey: "Software\Classes\CLSID\{{{#ShellExtGuid}}\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Apartment"; Tasks: shellmenu
Root: HKA; Subkey: "Software\Classes\AllFilesystemObjects\shellex\ContextMenuHandlers\{#ShellKeyName}"; ValueType: string; ValueName: ""; ValueData: "{{{#ShellExtGuid}}"; Flags: uninsdeletekey; Tasks: shellmenu

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent runasoriginaluser unchecked

[Code]
var
  PurgeUserData: Boolean;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if UninstallSilent then
    { Silent uninstall keeps user data unless /PURGE=1 is passed. }
    PurgeUserData := ExpandConstant('{param:PURGE|0}') = '1'
  else
    PurgeUserData := MsgBox(
      'Also remove your settings and undo history?' + #13#10 +
      '(Choose No to keep them for a future installation.)',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and PurgeUserData then
  begin
    DelTree(ExpandConstant('{userappdata}\{#AppDataDir}'), True, True, True);
    DelTree(ExpandConstant('{localappdata}\{#AppDataDir}'), True, True, True);
  end;
end;
