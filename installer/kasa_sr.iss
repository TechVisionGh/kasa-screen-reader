; Kasa Screen Reader Accessible Windows Installer (Inno Setup 6)
; Supports per-user least-privilege install, Safe Mode shortcut, and clean rollback/uninstall.

#ifndef MyAppVersion
  #define MyAppVersion "0.55.8"
#endif
#ifndef MyArch
  #define MyArch "x64"
#endif
#if MyArch != "x64"
  #error "Only the x64 Kasa application installer is supported."
#endif

[Setup]
AppId={{8D6B4A2E-1B3C-4E7B-9E2A-4F6D1A2C3B4D}
AppName=Kasa Screen Reader
AppVersion={#MyAppVersion}
AppPublisher=Kasa Screen Reader contributors
AppPublisherURL=https://github.com/TechVisionGh/kasa-screen-reader
DefaultDirName={localappdata}\KasaScreenReader
DefaultGroupName=Kasa Screen Reader
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
OutputDir=..\dist
OutputBaseFilename=KasaSetup-{#MyAppVersion}-{#MyArch}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
ChangesAssociations=yes
UninstallDisplayIcon={app}\KasaScreenReader.exe
; Updates install over the old version: same AppId and folder, no questions asked again, old files removed.
UsePreviousAppDir=yes
UsePreviousTasks=yes
DisableDirPage=auto
DisableProgramGroupPage=auto
DisableReadyPage=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; Optional settings for the guided path.
Name: "autostart"; Description: "&Start Kasa by itself when I sign in to Windows"; GroupDescription: "Starting Kasa:"
Name: "key_both"; Description: "Kasa key: &CapsLock or Insert (both)"; GroupDescription: "Kasa key (hold it with another key for Kasa commands):"; Flags: exclusive
Name: "key_capslock"; Description: "Kasa key: CapsLock only"; GroupDescription: "Kasa key (hold it with another key for Kasa commands):"; Flags: exclusive unchecked
Name: "key_insert"; Description: "Kasa key: Insert only"; GroupDescription: "Kasa key (hold it with another key for Kasa commands):"; Flags: exclusive unchecked
Name: "updates"; Description: "Check for &updates and ask me before installing them"; GroupDescription: "Updates:"
Name: "pictures"; Description: "Describe &pictures, stickers and GIFs as I reach them"; GroupDescription: "Pictures:"
Name: "pictureservice"; Description: "Use Kasa's free online picture service (only the picture is sent)"; GroupDescription: "Pictures:"; Flags: unchecked
Name: "emoji"; Description: "Read &emoji by name"; GroupDescription: "Reading:"
Name: "diagnostics"; Description: "Share an anonymous &health summary with the Kasa team when Kasa starts (no screen content)"; GroupDescription: "Helping fix problems:"; Flags: unchecked
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional icons:"

[INI]
; Kasa reads these when it starts (src/kasa_sr/core/setup_choices.py).
; Explicit new-profile voice default. Kasa ignores this marker for existing settings.
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "first_run_speech_driver"; String: "eloquence"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "start_at_sign_in"; String: "{code:Chosen|autostart}"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "kasa_keys"; String: "{code:KasaKeys}"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "keyboard_profile"; String: "{code:KeyboardProfile}"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "check_updates"; String: "{code:Chosen|updates}"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "describe_pictures"; String: "{code:Chosen|pictures}"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "community_ai"; String: "{code:Chosen|pictureservice}"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "speak_emoji"; String: "{code:Chosen|emoji}"; Check: WriteSetupChoices
Filename: "{app}\setup_choices.ini"; Section: "choices"; Key: "share_diagnostics"; String: "{code:Chosen|diagnostics}"; Check: WriteSetupChoices

[Registry]
; Register for the installing account (the ordinary player is in LocalAppData even with secure-reader setup).
; Open with and Default apps candidate only: never set an extension default or UserChoice.
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Kasa Player"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\shell\open\command"; ValueType: string; ValueData: """{app}\Browser\KasaPlayer.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\TechVisionGh.KasaPlayer.Media"; ValueType: string; ValueData: "Kasa media file"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\TechVisionGh.KasaPlayer.Media\shell\open\command"; ValueType: string; ValueData: """{app}\Browser\KasaPlayer.exe"" ""%1"""
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "Kasa Player"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Accessible audio and video playback"
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "Kasa Player"; ValueData: "Software\TechVisionGh\KasaPlayer\Capabilities"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".mp3"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp3"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".mp4"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.mp4\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp4"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".m4a"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4a"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".m4v"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.m4v\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4v"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".aac"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".aac"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".wav"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wav"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".webm"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.webm\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".webm"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".ogg"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ogg"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".oga"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.oga\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".oga"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".opus"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".opus"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".flac"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".flac"; ValueData: "TechVisionGh.KasaPlayer.Media"
Root: HKCU; Subkey: "Software\Classes\Applications\KasaPlayer.exe\SupportedTypes"; ValueType: string; ValueName: ".mov"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\.mov\OpenWithProgids"; ValueType: string; ValueName: "TechVisionGh.KasaPlayer.Media"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\TechVisionGh\KasaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mov"; ValueData: "TechVisionGh.KasaPlayer.Media"
; All-users install only: install a read-only secure reader directly from the installer payload.
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: string; ValueName: "ApplicationName"; ValueData: "Kasa Screen Reader"; Flags: uninsdeletekey; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: string; ValueName: "Description"; ValueData: "Read Windows secure screens and permission prompts"; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: string; ValueName: "Profile"; ValueData: "<HCIModel><Accommodation type=""severe vision""/></HCIModel>"; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: string; ValueName: "SimpleProfile"; ValueData: "screenreader"; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: string; ValueName: "ATExe"; ValueData: "KasaScreenReader.exe"; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: string; ValueName: "StartExe"; ValueData: "{commonpf}\Kasa Screen Reader\Secure\KasaSecureReader.exe"; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: string; ValueName: "StartParams"; ValueData: ""; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: dword; ValueName: "TerminateOnDesktopSwitch"; ValueData: "0"; Check: IsAdminInstallMode
Root: HKLM64; Subkey: "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\techvisiongh_kasa_v1"; ValueType: dword; ValueName: "PassiveAutoStartBehavior"; ValueData: "1"; Check: IsAdminInstallMode
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "KasaStartupHotkey"; ValueData: """{app}\Browser\KasaHotkey.exe"""; Flags: uninsdeletevalue
; Start at sign in: your own account's Run list, no admin rights needed. Removed on uninstall.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "KasaScreenReader"; ValueData: """{app}\KasaScreenReader.exe"""; Tasks: autostart; Flags: uninsdeletevalue; Check: WriteSetupChoices
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "KasaScreenReader"; ValueType: none; Flags: deletevalue; Check: WriteSetupChoices and not WizardIsTaskSelected('autostart')

[InstallDelete]
; Remove the previous version's program libraries before copying the new ones, so nothing old piles up.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\docs"
Type: filesandordirs; Name: "{app}\Browser"

[Files]
Source: "..\dist\KasaScreenReader\Secure\KasaSecureReader.exe"; DestDir: "{commonpf}\Kasa Screen Reader\Secure"; Flags: ignoreversion; Check: IsAdminInstallMode
Source: "..\dist\KasaScreenReader\Secure\secure_version.txt"; DestDir: "{commonpf}\Kasa Screen Reader\Secure"; Flags: ignoreversion; Check: IsAdminInstallMode
Source: "..\build\setup-sounds\kasa-exit.wav"; Flags: dontcopy
Source: "..\dist\KasaScreenReader\*"; DestDir: "{app}"; Excludes: "Secure\*"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\Kasa Browser"; Filename: "{app}\Browser\KasaBrowser.exe"
Name: "{autodesktop}\Kasa Browser"; Filename: "{app}\Browser\KasaBrowser.exe"
Name: "{group}\Kasa Player"; Filename: "{app}\Browser\KasaPlayer.exe"; Comment: "Kasa's accessible media player"
Name: "{autodesktop}\Kasa Player"; Filename: "{app}\Browser\KasaPlayer.exe"; Comment: "Kasa's accessible media player"
Name: "{group}\Kasa Screen Reader"; Filename: "{app}\KasaScreenReader.exe"; HotKey: "ctrl+alt+k"; Comment: "Start Kasa (Ctrl+Alt+K)"
Name: "{group}\Kasa Screen Reader (Safe Mode)"; Filename: "{app}\KasaScreenReader.exe"; Parameters: "--safe-mode"
Name: "{group}\Keyboard Reference & User Guide"; Filename: "notepad.exe"; Parameters: """{app}\docs\USER_GUIDE_AND_KEYMAP.md"""
Name: "{autodesktop}\Kasa Screen Reader"; Filename: "{app}\KasaScreenReader.exe"; Comment: "Start Kasa (Ctrl+Alt+K)"; Tasks: desktopicon

[Messages]
FinishedLabel=Kasa is installed. Press Control+Alt+K to start it later. Once Kasa is running, press your Kasa key with F1 to hear the keyboard commands.

[Run]
Filename: "{app}\Browser\KasaHotkey.exe"; Flags: nowait runasoriginaluser; Check: StartHotkeyLauncher
Filename: "{app}\KasaScreenReader.exe"; Description: "Launch Kasa Screen Reader"; Flags: nowait postinstall skipifsilent runasoriginaluser; Check: not LaunchRequested
; Kasa+U updates run the installer silently with /LAUNCH: start the new Kasa afterwards.
Filename: "{app}\KasaScreenReader.exe"; Flags: nowait runasoriginaluser; Check: LaunchRequested

[UninstallDelete]
; Downloaded only when asked for, after installation: the vision pack (camera and handwriting reading),
; the natural voices, and Kasa Browser's media tools. Kasa updates keep them; uninstalling removes them.
Type: filesandordirs; Name: "{localappdata}\KasaScreenReader\addons"
Type: filesandordirs; Name: "{localappdata}\KasaBrowser\MediaTools"

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM KasaHotkey.exe"; Flags: runhidden; RunOnceId: "StopKasaStartupHotkey"

[Code]
// At most one offer, only for a recognized legacy NVDA registration. The script
// revalidates the exact registry types and backup before making any change.
const
  NvdaAtKey = 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\nvda_nvda_v1';
  NvdaBackupKey = 'SOFTWARE\TechVisionGh\KasaScreenReader\NvdaRestartRepair';
  NvdaPolicyName = 'PassiveAutoStartBehavior';
  NvdaOriginalName = 'OriginalPolicy';

var
  ListenPage, ProfilePage: TWizardPage;
  QuickSetup, GuidedSetup: TNewRadioButton;
  ProfileStandard, ProfileNavigator, ProfileClassic: TNewRadioButton;
  SpokeProfileQuestion: Boolean;
  SetupVoice: Variant;
  PlayedIntroduction, PreserveChoices, UpdateInProgress, UpdateFinished, InstallStarted: Boolean;
  LastSpokenProgress, LastLoggedProgress: Integer;
  LastSpokenTick: Cardinal;
  SetupFocusTimer: UINT_PTR;
  LastSetupForeground, LastSetupFocused: HWND;
  LastSetupWords, PendingSetupPage: String;
  SetupFocusBusy: Boolean;
  NvdaOfferChecked: Boolean;

// Build-time generated from the same fixed script used by the manual Kasa repair.
#include "..\build\nvda-repair.inc"

function PlayShutdownSound(FileName: String; Module: Integer; Flags: Integer): Boolean;
  external 'PlaySoundW@winmm.dll stdcall';
function GetTickCount(): Cardinal;
  external 'GetTickCount@kernel32.dll stdcall';


function SetupProcessId(): DWORD;
  external 'GetCurrentProcessId@kernel32.dll stdcall';
function SetupSessionId(ProcessId: DWORD; var SessionId: DWORD): BOOL;
  external 'ProcessIdToSessionId@kernel32.dll stdcall';

procedure LogWindowsReaderPreference();
var
  Config, SessionKey: String;
  SessionId: DWORD;
begin
  // Read-only diagnostics: the Windows AT manager can start NVDA after UAC independently of Kasa.
  // Do not modify NVDA, Ease of Access Configuration, or Windows security policy.
  if RegQueryStringValue(HKLM64, 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility', 'Configuration', Config) then
    if Pos('nvda_nvda_v1', Lowercase(Config)) > 0 then
      Log('Windows has NVDA configured for secure/sign-in screens; preference preserved.');
  if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows NT\CurrentVersion\Accessibility', 'Configuration', Config) then
    if Pos('nvda_nvda_v1', Lowercase(Config)) > 0 then
      Log('Windows has NVDA configured for this user; preference preserved.');
  if SetupSessionId(SetupProcessId(), SessionId) then
  begin
    SessionKey := 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\Session' + IntToStr(SessionId);
    if RegQueryStringValue(HKLM64, SessionKey, 'Configuration', Config) then
      if Pos('nvda_nvda_v1', Lowercase(Config)) > 0 then
        Log('Windows has NVDA configured for this session transition; preference preserved.');
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  // Retire Kasa's own obsolete Ease of Access start request. Never touch another reader's state.
  RegDeleteValue(HKCU, 'Software\Microsoft\Windows NT\CurrentVersion\AccessibilityTemp', 'techvisiongh_kasa_v1');
  LogWindowsReaderPreference();
  // Kasa Browser and the Ctrl+Alt+K launcher use the .NET Framework 4.8 that comes with Windows 10
  // (May 2019 Update or later) and Windows 11, so Kasa no longer carries its own copy of .NET.
  if not IsDotNetInstalled(net48, 0) then
    SuppressibleMsgBox('Kasa Browser and the Control+Alt+K shortcut need Microsoft .NET Framework 4.8. ' +
      'It comes with Windows 10 (May 2019 Update or later) and Windows 11, but was not found here. ' +
      'Kasa Screen Reader will still install and work. To use Kasa Browser, install .NET Framework 4.8 from Microsoft.',
      mbInformation, MB_OK, IDOK);
end;

function ExistingInstall(): Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\KasaScreenReader.exe'));
end;

function WriteSetupChoices(): Boolean;
begin
  Result := not PreserveChoices;
end;

// During an update Kasa passes its own Windows voice, speed and volume (/KASAVOICE, /KASARATE, /KASAVOLUME),
// so the few words the installer says sound like Kasa did. Eloquence and the natural voices cannot run inside
// the installer; then Windows' default voice is used.
procedure PrepareVoice();
var
  Tokens: Variant;
  Wanted, Description: String;
  I: Integer;
begin
  if VarType(SetupVoice) <> varEmpty then
    Exit;
  SetupVoice := CreateOleObject('SAPI.SpVoice');
  Wanted := Lowercase(ExpandConstant('{param:KASAVOICE|}'));
  if Wanted <> '' then
  try
    Tokens := SetupVoice.GetVoices('', '');
    for I := 0 to Tokens.Count - 1 do
    begin
      Description := Tokens.Item(I).GetDescription(0);
      if Pos(Wanted, Lowercase(Description)) > 0 then
      begin
        SetupVoice.Voice := Tokens.Item(I);
        Break;
      end;
    end;
  except
    Log('The Kasa voice was not found; using the Windows default voice.');
  end;
  try
    SetupVoice.Rate := StrToIntDef(ExpandConstant('{param:KASARATE|0}'), 0);
    SetupVoice.Volume := StrToIntDef(ExpandConstant('{param:KASAVOLUME|100}'), 100);
  except
  end;
end;

function VoiceBusy(): Boolean;
var
  State: Integer;
begin
  Result := False;
  try
    if VarType(SetupVoice) <> varEmpty then
    begin
      State := SetupVoice.Status.RunningState;
      Result := State = 2;
    end;
  except
  end;
end;

function HasSwitch(SwitchName: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), SwitchName) = 0 then
      Result := True;
end;

// /KASAQUIETUPDATE: the member's voice (Eloquence or a natural voice) cannot run here, so the installer stays
// quiet instead of speaking in a second, different voice; Kasa says "updated" in its own voice when it starts.
// Only the warning that an update did not finish is still spoken (it uses SpeakSetupAlways).
function QuietUpdate(): Boolean;
begin
  Result := UpdateInProgress and HasSwitch('/KASAQUIETUPDATE');
end;

procedure SpeakSetupAlways(Message: String; Flags: Integer);
begin
  if UpdateInProgress and (Message <> '') then
    Log('Kasa update speech: ' + Message);
  try
    PrepareVoice();
    SetupVoice.Speak(Message, Flags);
    LastSpokenTick := GetTickCount();
  except
    Log('Windows speech is unavailable during setup.');
  end;
end;

procedure SpeakSetupWithFlags(Message: String; Flags: Integer);
begin
  if QuietUpdate() then
  begin
    Log('Kasa update (quiet): ' + Message);
    Exit;
  end;
  SpeakSetupAlways(Message, Flags);
end;


procedure SpeakSetup(Message: String);
begin
  SpeakSetupWithFlags(Message, 3);
end;



// Setup speaks its own native controls, even when elevated and the main reader cannot inspect them.
// The timer only inspects the installer GUI thread. It never starts another AT or sends keys.
function SetupForeground(): HWND;
  external 'GetForegroundWindow@user32.dll stdcall';
function SetupFocusedWindow(): HWND;
  external 'GetFocus@user32.dll stdcall';
function SetupCurrentThread(): DWORD;
  external 'GetCurrentThreadId@kernel32.dll stdcall';
function SetupWindowThread(Wnd: HWND; ProcessId: UINT_PTR): DWORD;
  external 'GetWindowThreadProcessId@user32.dll stdcall';
function SetupWindowText(Wnd: HWND; Buffer: String; MaxCount: Integer): Integer;
  external 'GetWindowTextW@user32.dll stdcall';
function SetupClassName(Wnd: HWND; Buffer: String; MaxCount: Integer): Integer;
  external 'GetClassNameW@user32.dll stdcall';
function SetupWindowStyle(Wnd: HWND; Index: Integer): Longint;
  external 'GetWindowLongW@user32.dll stdcall';
function SetupFindChild(Parent, AfterWnd: HWND; ClassName: String; WindowName: UINT_PTR): HWND;
  external 'FindWindowExW@user32.dll stdcall';
function SetupSetTimer(Wnd: HWND; ID: UINT_PTR; Interval: UINT; Callback: UINT_PTR): UINT_PTR;
  external 'SetTimer@user32.dll stdcall';
function SetupKillTimer(Wnd: HWND; ID: UINT_PTR): BOOL;
  external 'KillTimer@user32.dll stdcall';

function SpeakableCaption(Value: String): String;
begin
  StringChangeEx(Value, '&&', #1, True);
  StringChangeEx(Value, '&', '', True);
  StringChangeEx(Value, #1, '&', True);
  StringChangeEx(Value, '<', '', True);
  StringChangeEx(Value, '>', '', True);
  Result := Trim(Value);
end;

function CheckedWords(State: TCheckBoxState): String;
begin
  if State = cbChecked then Result := 'checked'
  else if State = cbGrayed then Result := 'partially checked'
  else Result := 'not checked';
end;

function DescribeSetupControl(Control: TWinControl): String;
var
  Choices: TNewCheckListBox;
  Item: Integer;
  ChoiceState: String;
begin
  Result := '';
  if Control = nil then Exit;
  if Control is TButton then
    Result := SpeakableCaption(TButton(Control).Caption) + ', button'
  else if Control is TRadioButton then
  begin
    if TRadioButton(Control).Checked then ChoiceState := 'selected' else ChoiceState := 'not selected';
    Result := SpeakableCaption(TRadioButton(Control).Caption) + ', radio button, ' + ChoiceState;
  end
  else if Control is TCheckBox then
    Result := SpeakableCaption(TCheckBox(Control).Caption) + ', check box, ' +
      CheckedWords(TCheckBox(Control).State)
  else if Control is TNewCheckListBox then
  begin
    Choices := TNewCheckListBox(Control);
    Item := Choices.ItemIndex;
    if (Item >= 0) and (Item < Choices.Items.Count) then
    begin
      Result := SpeakableCaption(Choices.ItemCaption[Item]);
      if Choices.ItemLevel[Item] = 0 then Result := Result + ', group'
      else Result := Result + ', ' + CheckedWords(Choices.State[Item]);
      if not Choices.ItemEnabled[Item] and (Choices.ItemLevel[Item] <> 0) then
        Result := Result + ', unavailable';
    end
    else Result := 'Options list';
  end
  else if Control = WizardForm.DirEdit then
    Result := 'Installation folder, edit field, ' + WizardForm.DirEdit.Text
  else if Control = WizardForm.GroupEdit then
    Result := 'Start menu folder, edit field, ' + WizardForm.GroupEdit.Text
  else if Control = WizardForm.ReadyMemo then
    Result := 'Setup summary, read only. ' + Copy(WizardForm.ReadyMemo.Text, 1, 1600)
  else if Control = WizardForm.PasswordEdit then
    Result := 'Protected edit field'
  else if Control is TEdit then
    Result := 'Edit field'
  else if Control is TComboBox then
    Result := TComboBox(Control).Text + ', combo box'
  else if Control is TCustomFolderTreeView then
    Result := 'Folder tree, ' + TCustomFolderTreeView(Control).Directory;
end;

function WindowWords(Wnd: HWND; ClassName: Boolean): String;
var
  Buf: String;
  Count: Integer;
begin
  SetLength(Buf, 1024);
  if ClassName then Count := SetupClassName(Wnd, Buf, 1024)
  else Count := SetupWindowText(Wnd, Buf, 1024);
  Result := Copy(Buf, 1, Count);
end;

// Inno's own Browse dialog mirrors its selected folder in a path edit.
// Only that known dialog/control is read; never look at another process or a password field.
function DescribeSetupDialog(Foreground, Focused: HWND): String;
var
  Kind, SelectedPath: String;
  PathWnd: HWND;
begin
  Result := '';
  SelectedPath := '';
  Kind := Lowercase(WindowWords(Focused, True));
  if Pos('button', Kind) > 0 then
    Result := SpeakableCaption(WindowWords(Focused, False)) + ', button'
  else if (Kind = 'tnewpathedit') and (Lowercase(WindowWords(Foreground, True)) = 'tselectfolderform') then
    Result := 'Folder path, edit field, ' + WindowWords(Focused, False)
  else if (Pos('treeview', Kind) > 0) and (Lowercase(WindowWords(Foreground, True)) = 'tselectfolderform') then
  begin
    PathWnd := SetupFindChild(Foreground, 0, 'TNewPathEdit', 0);
    if (PathWnd <> 0) and (SetupWindowThread(PathWnd, 0) = SetupCurrentThread()) then
      SelectedPath := WindowWords(PathWnd, False);
    Result := 'Folder tree, ' + SelectedPath;
  end
  else if Pos('edit', Kind) > 0 then
  begin
    if (SetupWindowStyle(Focused, -16) and $20) <> 0 then Result := 'Protected edit field'
    else Result := 'Edit field';
  end;
end;

procedure ResetSetupFocus();
begin
  LastSetupForeground := 0;
  LastSetupFocused := 0;
  LastSetupWords := '';
end;

procedure SetupFocusTick(Arg1: HWND; Arg2: UINT; Arg3: UINT_PTR; Arg4: DWORD);
var
  Foreground, Focused: HWND;
  Control: TWinControl;
  Words, Context, Kind: String;
  SameFocus: Boolean;
begin
  if SetupFocusBusy or WizardSilent() or (InstallStarted and not UpdateFinished) then Exit;
  SetupFocusBusy := True;
  try
    try
    Foreground := SetupForeground();
    Focused := SetupFocusedWindow();
    if (Foreground = 0) or (Focused = 0) or
       (SetupWindowThread(Foreground, 0) <> SetupCurrentThread()) or
       (SetupWindowThread(Focused, 0) <> SetupCurrentThread()) then
    begin
      // On another desktop/application, do not speak a stale setup utterance.
      if LastSetupForeground <> 0 then
      begin
        ResetSetupFocus();
        if VarType(SetupVoice) <> varEmpty then SpeakSetup('');
      end;
      Exit;
    end;
    Words := '';
    Context := '';
    SameFocus := (Foreground = LastSetupForeground) and (Focused = LastSetupFocused);
    Kind := Lowercase(WindowWords(Focused, True));
    // Read an edit's content on entry, not the entire path again after every typed character.
    if SameFocus and (Pos('edit', Kind) > 0) and (PendingSetupPage = '') then Exit;
    Control := nil;
    if Foreground = WizardForm.Handle then
    begin
      Control := WizardForm.ActiveControl;
      if Control <> nil then
      begin
        if Control.Handle = Focused then Words := DescribeSetupControl(Control);
      end;
      if Words = '' then Words := DescribeSetupDialog(Foreground, Focused);
      Context := PendingSetupPage;
      PendingSetupPage := '';
    end
    else
    begin
      Words := DescribeSetupDialog(Foreground, Focused);
      if Foreground <> LastSetupForeground then Context := WindowWords(Foreground, False);
    end;
    if (Words = '') and (Context = '') then Exit;
    if SameFocus and (Words = LastSetupWords) and (Context = '') then Exit;
    LastSetupForeground := Foreground;
    LastSetupFocused := Focused;
    LastSetupWords := Words;
    if Context <> '' then
    begin
      if Words <> '' then Words := Context + '. ' + Words else Words := Context;
    end;
    SpeakSetup(Words);
  except
    // Broken providers or unavailable speech must never make the installer unusable.
    Log('Kasa setup could not announce the focused control.');
    end;
  finally
    SetupFocusBusy := False;
  end;
end;

procedure StartSetupFocus();
begin
  if not WizardSilent() and not HasSwitch('/KASANOFOCUSSPEECH') then
    SetupFocusTimer := SetupSetTimer(0, 0, 160, CreateCallback(@SetupFocusTick));
end;

procedure StopSetupFocus();
begin
  if SetupFocusTimer <> 0 then
  begin
    SetupKillTimer(0, SetupFocusTimer);
    SetupFocusTimer := 0;
  end;
end;

procedure SetupFocusSelfTest();
var
  TestButton: TNewButton;
  TestList: TNewCheckListBox;
begin
  TestButton := TNewButton.Create(WizardForm);
  TestList := TNewCheckListBox.Create(WizardForm);
  try
    TestButton.Parent := WizardForm;
    TestButton.Caption := '&Browse...';
    if DescribeSetupControl(TestButton) <> 'Browse..., button' then
      RaiseException('Setup focus test: Browse button');
    TestButton.Caption := '< &Back';
    if DescribeSetupControl(TestButton) <> 'Back, button' then
      RaiseException('Setup focus test: Back button');
    TestButton.Caption := '&Next >';
    if DescribeSetupControl(TestButton) <> 'Next, button' then
      RaiseException('Setup focus test: Next button');
    TestButton.Caption := '&Finish';
    if DescribeSetupControl(TestButton) <> 'Finish, button' then
      RaiseException('Setup focus test: Finish button');
    if Pos('radio button, selected', DescribeSetupControl(QuickSetup)) = 0 then
      RaiseException('Setup focus test: selected radio option');
    if Pos('radio button, not selected', DescribeSetupControl(GuidedSetup)) = 0 then
      RaiseException('Setup focus test: unselected radio option');
    TestList.Parent := WizardForm;
    TestList.AddGroup('Settings', '', 0, nil);
    TestList.AddCheckBox('&Updates', '', 1, True, True, False, False, nil);
    TestList.ItemIndex := 1;
    if DescribeSetupControl(TestList) <> 'Updates, checked' then
      RaiseException('Setup focus test: checked option');
    TestList.Checked[1] := False;
    if DescribeSetupControl(TestList) <> 'Updates, not checked' then
      RaiseException('Setup focus test: changed check state');
    if Pos('Installation folder, edit field', DescribeSetupControl(WizardForm.DirEdit)) <> 1 then
      RaiseException('Setup focus test: folder edit');
    Log('Kasa installer focus self-test passed.');
  finally
    TestList.Free;
    TestButton.Free;
  end;
end;

procedure PlayUpdateShutdownSound();
begin
  if HasSwitch('/KASAQUIETCHIME') then
    Exit;
  try
    ExtractTemporaryFile('kasa-exit.wav');
    PlayShutdownSound(ExpandConstant('{tmp}\kasa-exit.wav'), 0, $00020002);
  except
    Log('Kasa update shutdown tone could not be played.');
  end;
end;

procedure StopPreview(Sender: TObject);
begin
  if VarType(SetupVoice) <> varEmpty then
    SpeakSetup('');
end;

procedure HearPreview(Sender: TObject);
begin
  SpeakSetup('Kasa setup uses Windows speech. Kasa starts with its bundled Eloquence engine after installation. ' +
    'You can change the voice in Kasa settings. The default Kasa keys ' +
    'are Caps Lock and Insert. Hold either one and press F1 after Kasa starts to hear the keyboard commands.');
end;

procedure InitializeWizard();
var
  Intro: TNewStaticText;
  PreviewButton, StopButton: TNewButton;
begin
  ListenPage := CreateCustomPage(wpSelectDir, 'Listen first',
    'Check your sound and decide how you want to set up Kasa.');
  Intro := TNewStaticText.Create(ListenPage);
  Intro.Parent := ListenPage.Surface;
  Intro.Top := ScaleY(4);
  Intro.WordWrap := True;
  Intro.AutoSize := False;
  Intro.Width := ListenPage.SurfaceWidth;
  Intro.Height := ScaleY(34);
  Intro.Caption := 'Setup uses Windows speech. Kasa will use Eloquent (Reed) for a new user profile.';

  PreviewButton := TNewButton.Create(ListenPage);
  PreviewButton.Parent := ListenPage.Surface;
  PreviewButton.SetBounds(0, ScaleY(44), ScaleX(144), ScaleY(26));
  PreviewButton.Caption := '&Hear Kasa setup';
  PreviewButton.OnClick := @HearPreview;

  StopButton := TNewButton.Create(ListenPage);
  StopButton.Parent := ListenPage.Surface;
  StopButton.SetBounds(ScaleX(154), ScaleY(44), ScaleX(100), ScaleY(26));
  StopButton.Caption := 'S&top speech';
  StopButton.OnClick := @StopPreview;

  QuickSetup := TNewRadioButton.Create(ListenPage);
  QuickSetup.Parent := ListenPage.Surface;
  QuickSetup.SetBounds(0, ScaleY(92), ListenPage.SurfaceWidth, ScaleY(24));
  QuickSetup.Caption := '&Start with recommended settings';
  QuickSetup.Checked := True;

  GuidedSetup := TNewRadioButton.Create(ListenPage);
  GuidedSetup.Parent := ListenPage.Surface;
  GuidedSetup.SetBounds(0, ScaleY(121), ListenPage.SurfaceWidth, ScaleY(24));
  GuidedSetup.Caption := '&Choose my keyboard and preferences';

  // Asked on every first install, quick or guided: which keyboard commands you already know.
  ProfilePage := CreateCustomPage(ListenPage.ID, 'Keyboard commands',
    'Which screen reader keyboard commands do you want to use?');
  Intro := TNewStaticText.Create(ProfilePage);
  Intro.Parent := ProfilePage.Surface;
  Intro.Top := ScaleY(4);
  Intro.WordWrap := True;
  Intro.AutoSize := False;
  Intro.Width := ProfilePage.SurfaceWidth;
  Intro.Height := ScaleY(34);
  Intro.Caption := 'You can change this later in Kasa settings, or with Kasa key, Control, Shift and K.';

  ProfileStandard := TNewRadioButton.Create(ProfilePage);
  ProfileStandard.Parent := ProfilePage.Surface;
  ProfileStandard.SetBounds(0, ScaleY(44), ProfilePage.SurfaceWidth, ScaleY(24));
  ProfileStandard.Caption := 'Kasa &Standard: I am new to screen readers, or I want Kasa''s own keys';
  ProfileStandard.Checked := True;

  ProfileNavigator := TNewRadioButton.Create(ProfilePage);
  ProfileNavigator.Parent := ProfilePage.Surface;
  ProfileNavigator.SetBounds(0, ScaleY(73), ProfilePage.SurfaceWidth, ScaleY(24));
  ProfileNavigator.Caption := 'Kasa &Navigator: I know NVDA keyboard commands';

  ProfileClassic := TNewRadioButton.Create(ProfilePage);
  ProfileClassic.Parent := ProfilePage.Surface;
  ProfileClassic.SetBounds(0, ScaleY(102), ProfilePage.SurfaceWidth, ScaleY(24));
  ProfileClassic.Caption := 'Kasa &Classic: I know JAWS keyboard commands';
  if HasSwitch('/KASAFOCUSSELFTEST') then SetupFocusSelfTest();
  StartSetupFocus();
end;

function KeyboardProfile(Param: String): String;
begin
  if ProfileNavigator.Checked then Result := 'navigator'
  else if ProfileClassic.Checked then Result := 'classic'
  else Result := 'standard';
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if (PageID = ListenPage.ID) or (PageID = ProfilePage.ID) then
    Result := ExistingInstall()
  else if PageID = wpSelectTasks then
    Result := ExistingInstall() or QuickSetup.Checked
  else if PageID = wpReady then
    Result := ExistingInstall();
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
var
  ProfileName, SetupName: String;
begin
  ProfileName := 'Kasa Standard';
  if ProfileNavigator.Checked then ProfileName := 'Kasa Navigator'
  else if ProfileClassic.Checked then ProfileName := 'Kasa Classic';
  if QuickSetup.Checked then SetupName := 'Recommended settings' else SetupName := 'Guided settings';
  Result := 'Setup: ' + SetupName + NewLine + 'Keyboard commands: ' + ProfileName + NewLine +
    'New user voice: Eloquent (Reed). Saved voice choices are kept.' + NewLine +
    NewLine + MemoDirInfo + NewLine + MemoGroupInfo + NewLine + MemoTasksInfo;
end;

procedure CurPageChanged(CurPageID: Integer);
var
  Words: String;
begin
  if WizardSilent() then Exit;
  Words := '';
  if (CurPageID = ListenPage.ID) and not PlayedIntroduction then
  begin
    PlayedIntroduction := True;
    Words := 'Welcome to Kasa setup. Use Tab or Shift Tab to move. ' +
      'Choose recommended settings or guided setup. Alt H previews Windows speech. Alt T stops speech.';
  end
  else if (CurPageID = ProfilePage.ID) and not SpokeProfileQuestion then
  begin
    SpokeProfileQuestion := True;
    Words := 'Keyboard commands. Use the arrow keys to choose your keyboard profile.';
  end
  else if CurPageID = wpReady then
    Words := 'Kasa is ready to install. Review the setup summary, then choose Install, or Back to make changes.'
  else if CurPageID = wpFinished then
    Words := 'Kasa installation complete. Choose Finish.'
  else if CurPageID <> wpInstalling then
    Words := WizardForm.PageNameLabel.Caption + '. ' + WizardForm.PageDescriptionLabel.Caption;
  ResetSetupFocus();
  if SetupFocusTimer <> 0 then
    PendingSetupPage := Words
  else if Words <> '' then
    SpeakSetup(Words);
end;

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
begin
  Result := HasSwitch('/LAUNCH');
end;

function StartHotkeyLauncher(): Boolean;
begin
  Result := LaunchRequested() or not WizardSilent();
end;

function SetupRegistryValuePresent(Root: Integer; Key, Name: String; var Present: Boolean): Boolean;
var
  Names: TArrayOfString;
  I: Integer;
begin
  Present := False;
  Result := RegGetValueNames(Root, Key, Names);
  if not Result then Exit;
  for I := 0 to GetArrayLength(Names) - 1 do
    if CompareText(Names[I], Name) = 0 then
      Present := True;
end;

function NvdaRepairNeeded(Root: Integer; AtKey, BackupKey: String): Boolean;
var
  Exe: String;
  Present: Boolean;
  Current, Original: Cardinal;
begin
  Result := False;
  if not RegQueryStringValue(Root, AtKey, 'ATExe', Exe) then Exit;
  if CompareText(Exe, 'nvda.exe') <> 0 then Exit;
  if not SetupRegistryValuePresent(Root, AtKey, NvdaPolicyName, Present) then Exit;
  Current := 2; // original value is absent
  if Present then
  begin
    if not RegQueryDWordValue(Root, AtKey, NvdaPolicyName, Current) then Exit;
    if Current <> 0 then Exit; // already modern or unknown
  end;
  if RegKeyExists(Root, BackupKey) then
  begin
    if not SetupRegistryValuePresent(Root, BackupKey, NvdaOriginalName, Present) then Exit;
    if Present then
    begin
      if not RegQueryDWordValue(Root, BackupKey, NvdaOriginalName, Original) then Exit;
      if Original <> Current then Exit; // do not overwrite an incompatible backup
    end;
  end;
  Result := True;
end;

function NvdaRepairVerified(): Boolean;
var
  Current, Original: Cardinal;
begin
  Result := False;
  if not RegQueryDWordValue(HKLM64, NvdaAtKey, NvdaPolicyName, Current) then Exit;
  if not RegQueryDWordValue(HKLM64, NvdaBackupKey, NvdaOriginalName, Original) then Exit;
  Result := (Current = 1) and ((Original = 0) or (Original = 2));
end;

function ShouldOfferNvdaRepair(SilentInstall, InAppUpdate, SuppressOffer, NeedsRepair: Boolean): Boolean;
begin
  // /LAUNCH is sent by Kasa+U after the person chooses Install now. Plain
  // unattended /SILENT and /VERYSILENT installations must remain noninteractive.
  Result := NeedsRepair and not SuppressOffer and (not SilentInstall or InAppUpdate);
end;

procedure OfferNvdaRestartRepair();
var
  Question, ProgramPath, Params, Status: String;
  Code: Integer;
  Started: Boolean;
begin
  if NvdaOfferChecked then Exit;
  NvdaOfferChecked := True;
  if not ShouldOfferNvdaRepair(WizardSilent(), LaunchRequested(),
    HasSwitch('/KASANOCOMPATIBILITYPROMPT') or HasSwitch('/KASAFOCUSSELFTEST'),
    NvdaRepairNeeded(HKLM64, NvdaAtKey, NvdaBackupKey)) then Exit;

  Question := 'Windows has NVDA registered with the older automatic-start setting. ' +
    'This can restart NVDA after you approve an administrator permission prompt. ' +
    'Would you like Kasa to repair that setting for this computer? ' +
    'NVDA remains installed and available on sign-in and secure screens. ' +
    'Windows security prompts are unchanged. You can undo the repair in Kasa Tools.';
  if not IsAdminInstallMode then
    Question := Question + ' Windows will request administrator permission if you choose Yes.';
  try
    // Deliberately speak the question even during an interactive quiet update.
    // Do not let focus polling interrupt the spoken question itself.
    SetupFocusBusy := True;
    try
      if not HasSwitch('/KASANOFOCUSSPEECH') then
        SpeakSetupAlways(Question + ' Choose Yes to repair or No to keep the present setting. No is selected.', 2);
    finally
      SetupFocusBusy := False;
    end;
    if MsgBox(Question, mbConfirmation, MB_YESNO or MB_DEFBUTTON2 or MB_SETFOREGROUND) <> IDYES then
    begin
      Log('NVDA automatic restart repair declined; installation remains complete.');
      Exit;
    end;
    // Recheck immediately after explicit consent. Do not repair an unknown/new
    // registration or a policy changed during the dialog.
    if not NvdaRepairNeeded(HKLM64, NvdaAtKey, NvdaBackupKey) then
    begin
      Log('NVDA automatic restart policy changed while the offer was open; left untouched.');
      Exit;
    end;
    ProgramPath := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
    Params := '-NoProfile -NonInteractive -EncodedCommand ' + NvdaRepairEncodedCommand();
    if IsAdminInstallMode then
      Started := Exec(ProgramPath, Params, '', SW_HIDE, ewWaitUntilTerminated, Code)
    else
      Started := ShellExec('runas', ProgramPath, Params, '', SW_HIDE, ewWaitUntilTerminated, Code);
    if Started and (Code = 0) and NvdaRepairVerified() then
      Status := 'NVDA automatic restart repair applied. Keep a working secure-screen reader available and sign out and back in before testing another permission prompt.'
    else
      Status := 'The NVDA automatic restart repair was not verified. Kasa is installed. You can check the setting later in Kasa Tools.';
    Log(Status);
    if not HasSwitch('/KASANOFOCUSSPEECH') then SpeakSetupAlways(Status, 2);
  except
    // Compatibility repair is optional; it must never abort setup or an update.
    Log('Optional NVDA compatibility repair could not be completed. Kasa installation is complete.');
  end;
end;

procedure NvdaOfferSelfTest();
var
  TestKey, AtKey, BackupKey: String;
begin
  // No actual third-party or machine registry is touched by the compilation smoke test.
  TestKey := 'Software\TechVisionGh\KasaSetupNvdaSelfTest_' + IntToStr(SetupProcessId()) + '_' + IntToStr(GetTickCount());
  AtKey := TestKey + '\AT';
  BackupKey := TestKey + '\Backup';
  if RegKeyExists(HKCU, TestKey) then RaiseException('Compatibility test key already exists.');
  try
    if NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Missing NVDA offered repair.');
    if not RegWriteStringValue(HKCU, AtKey, 'ATExe', 'nvda.exe') then RaiseException('Test registry unavailable.');
    if not NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Missing legacy policy not detected.');
    RegWriteDWordValue(HKCU, AtKey, NvdaPolicyName, 0);
    if not NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Legacy zero not detected.');
    RegWriteDWordValue(HKCU, AtKey, NvdaPolicyName, 1);
    if NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Modern policy offered repair.');
    RegWriteStringValue(HKCU, AtKey, NvdaPolicyName, '0');
    if NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Malformed policy offered repair.');
    RegWriteDWordValue(HKCU, AtKey, NvdaPolicyName, 0);
    RegWriteDWordValue(HKCU, BackupKey, NvdaOriginalName, 2);
    if NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Conflicting backup offered repair.');
    RegWriteDWordValue(HKCU, BackupKey, NvdaOriginalName, 0);
    if not NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Matching backup not detected.');
    RegWriteStringValue(HKCU, AtKey, 'ATExe', 'another.exe');
    if NvdaRepairNeeded(HKCU, AtKey, BackupKey) then RaiseException('Unrecognized registration offered repair.');
    if not ShouldOfferNvdaRepair(False, False, False, True) then RaiseException('Interactive install did not offer repair.');
    if not ShouldOfferNvdaRepair(True, True, False, True) then RaiseException('Kasa update did not offer repair.');
    if ShouldOfferNvdaRepair(True, False, False, True) then RaiseException('Unattended setup would prompt.');
    if ShouldOfferNvdaRepair(False, False, True, True) then RaiseException('Explicit opt-out ignored.');
    if ShouldOfferNvdaRepair(False, False, False, False) then RaiseException('Unaffected setup would prompt.');
    Log('Kasa NVDA compatibility offer self-test passed.');
  finally
    RegDeleteKeyIncludingSubkeys(HKCU, TestKey);
  end;
end;

// Close a running Kasa before files are replaced (an update while Kasa is talking must still succeed).
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  PreserveChoices := ExistingInstall();
  InstallStarted := True;
  PendingSetupPage := '';
  ResetSetupFocus();
  LastSpokenProgress := 0;
  LastLoggedProgress := 0;
  if PreserveChoices then
  begin
    UpdateInProgress := True;
    PlayUpdateShutdownSound();
  end;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM KasaConsole.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM KasaScreenReader.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM KasaHotkey.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(400);
  if UpdateInProgress then
    SpeakSetupWithFlags('Installing Kasa update.', 1)
  else
    SpeakSetupWithFlags('Installing Kasa.', 1);
  Result := '';
end;

procedure CurInstallProgressChanged(CurProgress, MaxProgress: Integer);
var
  Percent, Bucket: Integer;
  Progress64: Int64;
begin
  if not InstallStarted or (MaxProgress <= 0) then
    Exit;
  Progress64 := CurProgress;
  Percent := (Progress64 * 100) div MaxProgress;
  Bucket := (Percent div 10) * 10;
  if (Bucket > LastSpokenProgress) and (Bucket < 100) then
  begin
    if Bucket > LastLoggedProgress then
    begin
      LastLoggedProgress := Bucket;
      if UpdateInProgress then
        Log('Kasa update progress: ' + IntToStr(Bucket) + ' percent')
      else
        Log('Kasa installation progress: ' + IntToStr(Bucket) + ' percent');
    end;
    // A short update says nothing more until it is done. A slow one says how far it is, at most every
    // five seconds, and never cuts off its own words.
    if (GetTickCount() - LastSpokenTick > 5000) and not VoiceBusy() then
    begin
      LastSpokenProgress := Bucket;
      SpeakSetupWithFlags(IntToStr(Bucket) + ' percent.', 1);
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if InstallStarted and (CurStep = ssPostInstall) then
  begin
    UpdateFinished := True;
    if HasSwitch('/KASAFOCUSSELFTEST') then NvdaOfferSelfTest();
    OfferNvdaRestartRepair();
    if UpdateInProgress then
      Log('Kasa update progress: 100 percent')
    else
      Log('Kasa installation progress: 100 percent');
    if LaunchRequested() then
      SpeakSetupWithFlags('Done. Starting Kasa.', 2)
    else if UpdateInProgress then
      SpeakSetupWithFlags('Kasa update installed.', 2)
    else
      SpeakSetupWithFlags('Kasa installation complete.', 2);
  end;
end;

procedure DeinitializeSetup();
var
  Code: Integer;
begin
  StopSetupFocus();
  if InstallStarted and not UpdateFinished and not UpdateInProgress then
    SpeakSetupAlways('Kasa installation did not finish. You can try setup again.', 2);
  if UpdateInProgress and not UpdateFinished then
  begin
    // Setup has put the old files back. Never leave someone without their screen reader: start it again.
    SpeakSetupAlways('The Kasa update did not finish. Starting your current Kasa again.', 2);
    if LaunchRequested() then
    try
      if FileExists(ExpandConstant('{app}\KasaScreenReader.exe')) then
        Exec(ExpandConstant('{app}\KasaScreenReader.exe'), '', '', SW_SHOWNORMAL, ewNoWait, Code);
      if FileExists(ExpandConstant('{app}\Browser\KasaHotkey.exe')) then
        Exec(ExpandConstant('{app}\Browser\KasaHotkey.exe'), '', '', SW_HIDE, ewNoWait, Code);
    except
      Log('Kasa could not be started again after the failed update.');
    end;
  end;
end;
