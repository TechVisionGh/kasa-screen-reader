; Kasa Screen Reader Accessible Windows Installer (Inno Setup 6)
; Supports per-user least-privilege install, Safe Mode shortcut, and clean rollback/uninstall.

#ifndef MyAppVersion
  #define MyAppVersion "0.38.0"
#endif
#ifndef MyArch
  #define MyArch "x64"
#endif

[Setup]
AppId={{8D6B4A2E-1B3C-4E7B-9E2A-4F6D1A2C3B4D}
AppName=Kasa Screen Reader
AppVersion={#MyAppVersion}
AppPublisher=Kasa Screen Reader contributors
AppPublisherURL=https://github.com/kasa-screen-reader
DefaultDirName={localappdata}\KasaScreenReader
DefaultGroupName=Kasa Screen Reader
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=KasaSetup-{#MyAppVersion}-{#MyArch}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
#if MyArch == "ARM64"
ArchitecturesAllowed=arm64
ArchitecturesInstallIn64BitMode=arm64
#else
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif
CloseApplications=yes
UninstallDisplayIcon={app}\KasaScreenReader.exe
; Updates install over the old version: same AppId and folder, no questions asked again, old files removed.
UsePreviousAppDir=yes
UsePreviousTasks=yes
DisableDirPage=auto
DisableProgramGroupPage=auto
DisableReadyPage=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; Setup choices, like NVDA's and JAWS's: each is a check box or a choice you move to with the arrows.
Name: "autostart"; Description: "&Start Kasa by itself when I sign in to Windows"; GroupDescription: "Starting Kasa:"
Name: "key_both"; Description: "Kasa key: &CapsLock or Insert (both)"; GroupDescription: "Kasa key (hold it with another key for Kasa commands):"; Flags: exclusive
Name: "key_capslock"; Description: "Kasa key: CapsLock only"; GroupDescription: "Kasa key (hold it with another key for Kasa commands):"; Flags: exclusive unchecked
Name: "key_insert"; Description: "Kasa key: Insert only"; GroupDescription: "Kasa key (hold it with another key for Kasa commands):"; Flags: exclusive unchecked
Name: "updates"; Description: "Check for &updates and ask me before installing them"; GroupDescription: "Updates:"
Name: "pictures"; Description: "Describe &pictures, stickers and GIFs as I reach them"; GroupDescription: "Pictures:"
Name: "pictureservice"; Description: "Use Kasa's free online picture service (only the picture is sent)"; GroupDescription: "Pictures:"
Name: "emoji"; Description: "Read &emoji by name"; GroupDescription: "Reading:"
Name: "diagnostics"; Description: "Share an anonymous &health summary with the Kasa team when Kasa starts (no screen content)"; GroupDescription: "Helping fix problems:"; Flags: unchecked
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional icons:"
Name: "safemodeicon"; Description: "Create a &Safe Mode recovery shortcut"; GroupDescription: "Recovery:"

[INI]
; Kasa reads these when it starts (src/kasa_sr/core/setup_choices.py).
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "start_at_sign_in"; String: "{code:Chosen|autostart}"
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "kasa_keys"; String: "{code:KasaKeys}"
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "check_updates"; String: "{code:Chosen|updates}"
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "describe_pictures"; String: "{code:Chosen|pictures}"
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "community_ai"; String: "{code:Chosen|pictureservice}"
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "speak_emoji"; String: "{code:Chosen|emoji}"
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "share_diagnostics"; String: "{code:Chosen|diagnostics}"

[Registry]
; Start at sign in: your own account's Run list, no admin rights needed. Removed on uninstall.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "KasaScreenReader"; ValueData: """{app}\KasaScreenReader.exe"""; Tasks: autostart; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "KasaScreenReader"; ValueType: none; Flags: deletevalue; Check: not WizardIsTaskSelected('autostart')

[InstallDelete]
; Remove the previous version's program libraries before copying the new ones, so nothing old piles up.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\docs"

[Files]
Source: "..\dist\KasaScreenReader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\Kasa Screen Reader"; Filename: "{app}\KasaScreenReader.exe"; HotKey: ctrl+alt+k; Comment: "Start Kasa (Ctrl+Alt+K)"
Name: "{group}\Kasa Screen Reader (Safe Mode)"; Filename: "{app}\KasaScreenReader.exe"; Parameters: "--safe-mode"
Name: "{group}\Keyboard Reference & User Guide"; Filename: "notepad.exe"; Parameters: """{app}\docs\USER_GUIDE_AND_KEYMAP.md"""
Name: "{autodesktop}\Kasa Screen Reader"; Filename: "{app}\KasaScreenReader.exe"; HotKey: ctrl+alt+k; Comment: "Start Kasa (Ctrl+Alt+K)"; Tasks: desktopicon

[Messages]
FinishedLabel=Kasa Screen Reader is installed. Please join the Kasa testers community on WhatsApp to send your issues and ideas: tick the box below, or press Kasa+Alt+J at any time.

[Run]
Filename: "{app}\KasaScreenReader.exe"; Description: "Launch Kasa Screen Reader"; Flags: nowait postinstall skipifsilent
Filename: "https://chat.whatsapp.com/BhE5xVMjQtr3GaxWLgdz4w"; Description: "Join the Kasa testers community on WhatsApp and send your issues there (you can also press Kasa+Alt+J later)"; Flags: shellexec nowait postinstall skipifsilent
; Kasa+U updates run the installer silently with /LAUNCH: start the new Kasa afterwards.
Filename: "{app}\KasaScreenReader.exe"; Flags: nowait; Check: LaunchRequested

[Code]
function Chosen(Task: String): String;
begin
  if WizardIsTaskSelected(Task) then Result := '1' else Result := '0';
end;

function KasaKeys(Param: String): String;
begin
  if WizardIsTaskSelected('key_capslock') then Result := 'capslock'
  else if WizardIsTaskSelected('key_insert') then Result := 'insert'
  else Result := 'capslock,insert';
end;

function LaunchRequested(): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/LAUNCH') = 0 then
      Result := True;
end;

// Close a running Kasa before files are replaced (an update while Kasa is talking must still succeed).
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM KasaScreenReader.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM KasaConsole.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(400);
  Result := '';
end;
