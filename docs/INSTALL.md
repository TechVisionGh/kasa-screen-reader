# Installing Kasa Screen Reader

Kasa is free and open source (MIT licence). Everything below can be done with the keyboard and a screen reader.

## What you need

- x64 Windows 10 or Windows 11. The separate 32-bit Kasa installer is discontinued.
  To check: press Windows+Pause, or open Settings, System, About, and read "System type".
- About 60 MB of free space. Voices and other extras are downloaded later, only if you choose them.
- No administrator rights. Kasa installs for your own Windows account.
- Optional: a braille display that follows the USB HID braille standard. The official Kasa installer includes the Eloquence engine.

## Download

Get the newest installer from the [releases page](https://github.com/TechVisionGh/kasa-screen-reader/releases/latest)
or the [Kasa page at techvisiongh.com](https://techvisiongh.com/downloads/kasa-screen-reader):

- `KasaSetup-<version>-x64.exe` for x64 Windows.
- If you installed a legacy 32-bit Kasa on x64 Windows, back up your settings first and install the x64 edition manually; the 32-bit updater deliberately does not download the x64 installer. A 32-bit Windows PC cannot run the new installer.

## Check the download is genuine

Each release lists a SHA-256 checksum for each installer. In PowerShell, type `Get-FileHash`, a space, the
path of the installer in quotes, and press Enter. For example:

    Get-FileHash "$env:USERPROFILE\Downloads\KasaSetup-0.57.9-x64.exe"

The long code it reads out must match the checksum on the release page exactly. If it does not, do not run the
file, and tell us.

## Windows SmartScreen

Until Kasa's installers are code-signed (see [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md)), Windows may
show "Windows protected your PC". When the checksum matches, choose **More info** (Tab to it and press Enter),
then **Run anyway**.

## Install

1. Run the installer. Its Windows speech reads the focused controls, including Back, Next, Browse,
   the folder path, radio buttons and setup options. Tab and Shift+Tab move between controls.
   Select a folder with the arrow keys in Browse, or enter its path directly. You can use
   `/KASANOFOCUSSPEECH` to turn off the installer’s automatic focus speech when using another screen reader.
2. Choose **Start with recommended settings**, or **Choose my keyboard and preferences** to pick your
   keyboard commands and options. The options are check boxes; Space turns each one on or off:
   - start Kasa when you sign in to Windows
   - the Kasa key: Caps Lock, Insert, or both
   - check for updates (Kasa always asks before installing one)
   - describe pictures, and whether to use Kasa's free online picture service
   - share an anonymous health summary (off unless you turn it on)
   - a desktop shortcut
3. Press Enter on Install, then Finish. Kasa starts and says it is ready.

Silent install for schools and offices: `KasaSetup-<version>-x64.exe /VERYSILENT /NORESTART`.

## Eloquence on first start

The setup wizard speaks with Windows voices, because it runs before Kasa. Once Kasa starts,
the official Windows installer includes Eloquent (powered by the third-party ETI Eloquence engine) as its default voice, with the ten supported
language dialects. NVDA and separate engine installation are not required. The bundled runtime
supersedes older Eloquence copies while retaining voice, language, rate and volume preferences.
Other explicitly selected synthesizers are preserved.

If Eloquent cannot start, Kasa explains the temporary Windows voice fallback and keeps
the preferred synthesizer. Repair or reinstall the official Kasa package if its engine files
are missing. You can select a different synthesizer in Kasa settings.

## First steps

- **Ctrl+Alt+K** starts Kasa from anywhere.
- **Kasa+K** opens the Kasa menu: settings, tools, help and exit. The Kasa key is Caps Lock or Insert.
- **Kasa+1** turns on keyboard help: press any key to hear what it does. Press Kasa+1 again to leave.
- **Kasa+Q** turns Kasa off (press twice to confirm).
- **Help, Lessons** in the Kasa menu opens a practice window and teaches the main keys step by step.

The full key list is in the [user guide](USER_GUIDE_AND_KEYMAP.md).

## Using Kasa on a computer with NVDA, JAWS or Narrator

You can keep your other screen reader. While it runs, Kasa says so and sleeps: no second voice, and every key
goes to the other screen reader. Turn the other one off and Kasa says it is back.

## Windows permission prompts and NVDA

Installing just for your account does not require administrator permissions. To install Kasa's
secure-screen helper, choose Install for all users, then review the Windows permission prompt.
The first such prompt appears before the helper has been installed; use your existing trusted
screen reader or Windows Narrator if it is silent. Kasa does not launch NVDA or send input
on secure screens. Windows may independently restart a screen reader configured for sign-in
or desktop transitions. Setup checks for NVDA's older automatic-start setting during
interactive installations and in-app updates. If found, it offers a spoken Yes or No
repair question after the Kasa files are installed. No is the default. Choosing Yes
changes only the Windows auto-start policy for NVDA on this computer, reusing the
existing administrator approval on an all-users install or requesting permission on a
current-user install. If you decline or Windows refuses permission, Kasa is installed
normally. Computers with no relevant NVDA registration or with the newer setting do
not see the question.

The original value is backed up. To repair later or restore it, open Kasa Settings
(Kasa+K, or the profile's settings command), choose General, and Tab to **NVDA
automatic restart diagnosis and repair**. The separate **Windows permission screens**
button checks whether Kasa's protected reader is installed and registered and offers
the sign-in and admin-prompt controls when available. Both buttons are also in the Tools
menu (Alt+T). The diagnosis is always available, even if the repair is not needed or
the secure-screen helper is missing; it reads the two NVDA startup preferences without
changing them. Use Apply first if you have pending settings edits. No NVDA sign-in
preferences, secure-screen speech, security settings, or running readers are changed. The first permission prompt may still use the old behavior.
Keep a working secure-screen reader available, then sign out and back in before retesting.
Plain unattended /SILENT or /VERYSILENT deployments do not prompt. If a deployment
uses /LAUNCH to start Kasa too, add /KASANOCOMPATIBILITYPROMPT to suppress the offer.

## Updates

Kasa tells you when a new version is ready and asks before installing it; **Kasa+U** installs it. Your settings
are kept. To try new versions early, turn on "Get test versions (beta) before everyone else" in Kasa settings,
General.

## Uninstall

Open Settings, Apps, Installed apps, find Kasa Screen Reader, and choose Uninstall. This also removes the voices
and packs Kasa downloaded. Your settings folder, `%APPDATA%\KasaScreenReader`, is kept in case you reinstall.
