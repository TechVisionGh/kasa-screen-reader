<#
.SYNOPSIS
    Builds the supported x64 edition of Kasa Screen Reader for 64-bit Windows: tests, executables and installer.
.DESCRIPTION
    Requires Windows 10/11 and Python 3.10+ on PATH. Installs build dependencies into a local .venv.
    Produces:
      dist\KasaScreenReader\KasaScreenReader.exe          (windowed screen reader)
      dist\KasaScreenReader\KasaConsole.exe   (same program with a console, for --diag / --say)
      dist\KasaSetup-<version>.exe           (if Inno Setup 6 is installed)
#>
param(
    [ValidateSet("x64")]
    [string]$Arch = "x64",
    [string]$Version = "",
    [switch]$SkipInstaller,
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$SourceVersion = (& $Python -c "import sys; sys.path.insert(0, 'src'); from kasa_sr import __version__; print(__version__)")
if ($LASTEXITCODE -ne 0 -or $SourceVersion -notmatch '^\d+\.\d+\.\d+$') {
    throw "Could not determine Kasa's version from the source."
}
if ($Version -and $Version -ne $SourceVersion) {
    throw "Installer version $Version does not match the app version $SourceVersion."
}
$Version = $SourceVersion
# The downloadable vision pack (src/kasa_sr/vision_comm/vision_pack.py) is pinned to CPython 3.12 wheels.
$PyVersion = (& $Python -c "import sys; print('%d.%d' % sys.version_info[:2])")
if ($PyVersion -ne "3.12") { throw "Build Kasa with Python 3.12 (found $PyVersion): the vision pack is made for it." }
$PyBits = (& $Python -c "import struct; print(8 * struct.calcsize('P'))")
if ($PyBits -ne "64") { throw "The x64 build needs 64-bit Python 3.12 (found $PyBits-bit)." }
$PyMachine = (& $Python -c "import platform; print(platform.machine().upper())")
if ($PyMachine -notin @("AMD64", "X86_64")) { throw "Kasa requires x64 Python (found $PyMachine)." }
Write-Host "Building Kasa Screen Reader v$Version ($Arch) in $(Get-Location)"

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create virtual environment with $Python." }
}
$py = ".\.venv\Scripts\python.exe"
$VenvArch = (& $py -c "import platform,struct; print(str(8*struct.calcsize('P')) + ':' + platform.machine().upper())")
if ($LASTEXITCODE -ne 0 -or $VenvArch -notin @("64:AMD64","64:X86_64")) { throw "Existing .venv is not x64 Python. Remove .venv and rebuild." }
& $py -m pip install --upgrade pip --quiet
# OpenCV, NumPy, ONNX Runtime, tokenizers and the handwriting model are NOT bundled any more (about 245 MB).
# Kasa downloads them as the vision pack the first time someone uses the camera or reads handwriting.
& $py -m pip install --quiet "comtypes>=1.4.0" "pywin32>=306" "pyinstaller>=6.0" "pypdf>=6,<7" "Cython>=3.1,<4" "setuptools>=70"
if ($LASTEXITCODE -ne 0) { throw "Dependency install failed." }

# Unit tests before packaging
$env:PYTHONPATH = "src"
& $py -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed; aborting Windows build." }

# Verify the actual native Windows API without disrupting the runner network.
& $py -c "from kasa_sr.core.status import read_native_network_snapshot; s=read_native_network_snapshot(); assert s is not None and s.connected is not None and s.internet is not None, 'Windows connectivity query unavailable'; print('Windows network connectivity probe ready')"
if ($LASTEXITCODE -ne 0) { throw "Native Windows network probe failed." }

# Pre-generate the UI Automation COM wrapper so the frozen app does not need to write it at runtime
& $py -c "import comtypes.client as c; c.GetModule('UIAutomationCore.dll'); print('UIA typelib wrapper ready')"
if ($LASTEXITCODE -ne 0) { throw "Could not generate UI Automation wrapper." }

# Compile selected algorithms to native extensions. Fail closed if protection or staged tests fail.
& $py scripts/protect_release.py
if ($LASTEXITCODE -ne 0) { throw "Native release protection failed." }
$env:PYTHONPATH = "build/protected-src"
& $py -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw "Protected-source regression tests failed." }

# Stamp the build: Git commit, time and a hash of the original source, so a built Kasa can prove which public
# source it came from (core/provenance.py, read by "About Kasa" and --about).
& $py scripts/write_build_info.py build/protected-src/kasa_sr src/kasa_sr
if ($LASTEXITCODE -ne 0) { throw "Could not write the build stamp." }

$common = @(
    "--noconfirm", "--clean",
    "--paths", "build/protected-src",
    "--hidden-import", "kasa_sr.speech.assistant_commands",
    "--hidden-import", "kasa_sr.speech.assistant_actions",
    "--hidden-import", "kasa_sr.speech.text_cleanup",
    "--hidden-import", "kasa_sr.speech.emoji_speech",
    "--hidden-import", "kasa_sr.speech.twi_phonetic",
    "--hidden-import", "kasa_sr.platform_win.uia_helper",
    "--hidden-import", "difflib",
    "--hidden-import", "unicodedata",
    "--collect-submodules", "comtypes.gen",
    "--hidden-import", "win32com.client",
    "--hidden-import", "pythoncom",
    "--exclude-module", "numpy", "--exclude-module", "cv2",
    "--exclude-module", "onnxruntime", "--exclude-module", "tokenizers",
    # pywin32's MFC user interface layer (win32ui/Pythonwin, with mfc140u.dll) is never used by Kasa; only
    # optional, guarded imports in win32com reach it. Leaving it out saves about 7 MB.
    "--exclude-module", "win32ui", "--exclude-module", "win32uiole", "--exclude-module", "dde",
    "--exclude-module", "pywin", "--exclude-module", "tkinter",
    "--add-data", "docs;docs",
    "--add-data", "LICENSE;.",
    "--add-data", "build\protected-src\kasa_sr\_build_info.json;kasa_sr",
    "--add-data", "src\kasa_sr\speech\dictionaries;kasa_sr\speech\dictionaries",
    "--add-data", "src\kasa_sr\speech\emoji_names.json;kasa_sr\speech",
    "--add-data", "src\kasa_sr\speech\english_ipa.tsv.gz;kasa_sr\speech",
    "--add-data", "src\kasa_sr\apps\reaper_bridge.lua;kasa_sr\apps"
)
# DLLs the vision pack's native modules load from the program folder. PyInstaller only adds them when a bundled
# module needs them, and nothing bundled does any more: OpenCV and tokenizers are abi3 builds (python3.dll),
# ONNX Runtime needs the C++ runtime. Checked against the pinned wheels' import tables.
$pyHome = (& $py -c "import sys; print(sys.base_prefix)")
$runtimeDlls = @(Join-Path $pyHome "python3.dll")
# The x64 application uses the 64-bit C++ runtime.
$sysFolder = "System32"
$cppDlls = @("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")
foreach ($dll in $cppDlls) {
    $runtimeDlls += Join-Path $env:SystemRoot "$sysFolder\$dll"
}
foreach ($dll in $runtimeDlls) {
    if (-not (Test-Path -LiteralPath $dll)) {
        throw "$dll is missing. Install the Microsoft Visual C++ Redistributable ($Arch) and rebuild."
    }
    $common += @("--add-binary", "$dll;.")
}
foreach ($module in Get-Content "packaging\vision_pack_stdlib.txt") {
    if ($module -and -not $module.StartsWith("#")) { $common += @("--hidden-import", $module.Trim()) }
}

& $py -m PyInstaller @common --windowed --name "KasaScreenReader" "packaging\kasa_launcher.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (windowed) failed." }
& $py -m PyInstaller @common --console --name "KasaConsole" --distpath "build\console-dist" "packaging\kasa_launcher.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (console) failed." }
Copy-Item "build\console-dist\KasaConsole\KasaConsole.exe" "dist\KasaScreenReader\" -Force
# ECI is x86; do not let x64 PyInstaller treat it as a native Python dependency.
& $py scripts/stage_eloquence.py "dist/KasaScreenReader/Eloquence"
if ($LASTEXITCODE -ne 0) { throw "Bundled Eloquence runtime integrity or staging failed." }
# Full synthesis into a non-audible PCM buffer, independent of the CI machine's sound card or NVDA.
& "dist\KasaScreenReader\KasaConsole.exe" --eloquence-self-test
if ($LASTEXITCODE -ne 0) { throw "Bundled Eloquence did not synthesize valid US and UK speech." }
$env:PYTHONPATH = "src"
& "dist\KasaScreenReader\KasaConsole.exe" --protection-self-test
if ($LASTEXITCODE -ne 0) { throw "Native release modules failed the frozen self-test." }
# The UI Automation helper process must start in the built program and say it is ready (0.56.83 closed at once).
$helperOut = '{"id": 1, "op": "ping"}', '{"op": "quit"}' | & "dist\KasaScreenReader\KasaConsole.exe" --uia-helper
if (-not ($helperOut -match '"ready": true')) { throw "The UI Automation helper did not start: $helperOut" }

& "dist\KasaScreenReader\KasaConsole.exe" --process-supervisor-self-test
if ($LASTEXITCODE -ne 0) { throw "The independent recovery helper failed its native smoke test." }

# Both C# programs target the .NET Framework 4.8 built into Windows 10 and 11: no runtime is bundled
# (the self-contained .NET 8 builds added about 160 MB).
& dotnet publish "browser/KasaBrowser.csproj" -c Release -o "dist/KasaScreenReader/Browser"
if ($LASTEXITCODE -ne 0) { throw "Kasa Browser build failed." }
# A distinct executable name enables Windows Open with without claiming the browser as a player.
Copy-Item -LiteralPath "dist/KasaScreenReader/Browser/KasaBrowser.exe" -Destination "dist/KasaScreenReader/Browser/KasaPlayer.exe" -Force
# .NET Framework binding redirects are looked up by executable filename.
if (Test-Path -LiteralPath "dist/KasaScreenReader/Browser/KasaBrowser.exe.config") {
    Copy-Item -LiteralPath "dist/KasaScreenReader/Browser/KasaBrowser.exe.config" -Destination "dist/KasaScreenReader/Browser/KasaPlayer.exe.config" -Force
}
& dotnet publish "launcher/KasaHotkey.csproj" -c Release -o "dist/KasaScreenReader/Browser"
if ($LASTEXITCODE -ne 0) { throw "Kasa hotkey launcher build failed." }
Get-ChildItem "dist/KasaScreenReader/Browser" -Include "*.xml", "*.pdb" -Recurse | Remove-Item -Force
# A separate x64 secure-desktop reader, with no access to Kasa's normal runtime or settings.
& dotnet publish "secure_reader/KasaSecureReader.csproj" -c Release -o "dist/KasaScreenReader/Secure"
if ($LASTEXITCODE -ne 0) { throw "Kasa secure reader build failed." }
$secureTest = Start-Process -FilePath "dist/KasaScreenReader/Secure/KasaSecureReader.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($secureTest.ExitCode -ne 0) { throw "Kasa secure reader smoke test failed." }
Set-Content -Path "dist/KasaScreenReader/Secure/secure_version.txt" -Value $Version -Encoding ascii


# The bridge is 64-bit because VirtualDJ is 64-bit only.
# Kasa Bridge for VirtualDJ: a small C++ plugin VirtualDJ loads from Plugins64\AutoStart, so Kasa can read every
# edition of VirtualDJ (Network Control needs a Pro licence). Built with the Visual C++ compiler and tested by
# loading it as VirtualDJ does.
$vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw "The Visual C++ compiler was not found for Kasa Bridge." }
$vcvars = Join-Path $vs "VC\Auxiliary\Build\vcvars64.bat"
New-Item -ItemType Directory -Force -Path "build\vdj" | Out-Null
New-Item -ItemType Directory -Force -Path "dist\KasaScreenReader\VirtualDJ" | Out-Null
$compile = "call `"$vcvars`" >nul && cl /nologo /O2 /EHsc /std:c++17 /MT /LD vdj_bridge\KasaBridge.cpp " +
           "/Fobuild\vdj\ /Fe:`"dist\KasaScreenReader\VirtualDJ\Kasa Bridge.dll`" /link /DEF:vdj_bridge\KasaBridge.def " +
           "&& cl /nologo /O2 /EHsc /std:c++17 /MT vdj_bridge\BridgeTest.cpp /Fobuild\vdj\ /Fe:build\vdj\BridgeTest.exe"
& cmd /c $compile
if ($LASTEXITCODE -ne 0) { throw "Kasa Bridge for VirtualDJ did not build." }
Remove-Item "dist\KasaScreenReader\VirtualDJ\Kasa Bridge.lib", "dist\KasaScreenReader\VirtualDJ\Kasa Bridge.exp" -ErrorAction SilentlyContinue
& "build\vdj\BridgeTest.exe" "dist\KasaScreenReader\VirtualDJ\Kasa Bridge.dll"
if ($LASTEXITCODE -ne 0) { throw "Kasa Bridge for VirtualDJ failed its self-test." }

# Kasa Bridge for Premiere Pro: a UXP plugin, shipped as a .ccx (a zip with manifest.json at its top), which
# Adobe's installer (Creative Cloud) installs. Kasa+Alt+I in Premiere runs that installer.
New-Item -ItemType Directory -Force -Path "dist\KasaScreenReader\Premiere" | Out-Null
Remove-Item "build\KasaBridge-premiere.zip" -ErrorAction SilentlyContinue
Compress-Archive -Path "premiere_bridge\*" -DestinationPath "build\KasaBridge-premiere.zip" -Force
Copy-Item "build\KasaBridge-premiere.zip" "dist\KasaScreenReader\Premiere\KasaBridge.ccx" -Force
if (-not (Test-Path "dist\KasaScreenReader\Premiere\KasaBridge.ccx")) { throw "Kasa Bridge for Premiere was not packaged." }
$hotkeyTest = Start-Process -FilePath "dist/KasaScreenReader/Browser/KasaHotkey.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($hotkeyTest.ExitCode -ne 0) { throw "The packaged Kasa launcher could not register Ctrl+Alt+K or locate Kasa." }
# yt-dlp, Deno and FFmpeg are no longer bundled (they were over 500 MB): Kasa Browser downloads the pinned,
# checksum-verified tools the first time someone saves media. On the build server, check that download works.
if ($env:GITHUB_ACTIONS -eq "true") {
    $mediaTest = Start-Process -FilePath "dist/KasaScreenReader/Browser/KasaBrowser.exe" -ArgumentList "--media-self-test" -Wait -PassThru
    if ($mediaTest.ExitCode -ne 0) { throw "Kasa Browser media self-test (download, verify, convert) failed." }
}
if ($env:GITHUB_ACTIONS -eq "true") {
    $browserLog = Join-Path $env:RUNNER_TEMP "kasa-webview-smoke.log"
    $browserArgs = '--browser-self-test "{0}"' -f $browserLog
    $browserTest = Start-Process -FilePath "dist/KasaScreenReader/Browser/KasaPlayer.exe" -ArgumentList $browserArgs -Wait -PassThru
    if (Test-Path -LiteralPath $browserLog) { Get-Content -LiteralPath $browserLog }
    if ($browserTest.ExitCode -ne 0) { throw "Kasa Browser WebView2 smoke test failed." }
}

$ExePath = "dist\KasaScreenReader\KasaScreenReader.exe"
$Hash = (Get-FileHash -Path $ExePath -Algorithm SHA256).Hash
"$Hash  KasaScreenReader.exe ($Arch v$Version)" | Out-File -FilePath "dist\KasaScreenReader.sha256" -Encoding utf8
Write-Host "Built $ExePath (SHA256: $Hash)"

# Smoke test the frozen build
& "dist\KasaScreenReader\KasaConsole.exe" --diag
if ($LASTEXITCODE -ne 0) { throw "Frozen build failed its --diag smoke test." }
# Verify the x64 vision and natural voice downloads in CI.
if ($env:GITHUB_ACTIONS -eq "true") {
    # Download the vision pack the way a user would, then read handwriting with it in the frozen program.
    & "dist\KasaScreenReader\KasaConsole.exe" --install-vision-pack
    if ($LASTEXITCODE -ne 0) { throw "The frozen build could not install the vision pack." }
    & "dist\KasaScreenReader\KasaConsole.exe" --document-self-test
    if ($LASTEXITCODE -ne 0) { throw "Frozen build failed offline handwriting recognition with the vision pack." }
    # Download the natural voices like a user would, then make speech with each model in the frozen program.
    & "dist\KasaScreenReader\KasaConsole.exe" --natural-voice-self-test
    if ($LASTEXITCODE -ne 0) { throw "Frozen build failed the natural voice check." }
    & "dist\KasaScreenReader\KasaConsole.exe" --natural-listen-self-test
    if ($LASTEXITCODE -ne 0) { throw "Frozen build failed the speech recognition check." }
}
$installedMb = [Math]::Round(((Get-ChildItem "dist\KasaScreenReader" -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
Write-Host "Program folder size: $installedMb MiB"
& $py scripts/check_package_size.py program "dist/KasaScreenReader"
if ($LASTEXITCODE -ne 0) { throw "Kasa program folder exceeds the package size budget or cannot be measured." }

if (-not $SkipInstaller) {
    $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($Iscc) {
        & $py -c "from pathlib import Path; from kasa_sr.speech.earcons import ensure_sound; folder=Path('build/setup-sounds'); ensure_sound(folder, 'exit').replace(folder/'kasa-exit.wav')"
        if ($LASTEXITCODE -ne 0) { throw "Could not generate the installer shutdown tone." }
        python scripts/generate_nvda_setup_include.py
        if ($LASTEXITCODE -ne 0) { throw "Could not generate shared NVDA compatibility repair." }
        & $Iscc /DMyAppVersion=$Version /DMyArch=$Arch "installer\kasa_sr.iss"
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }
        & $py scripts/check_package_size.py installer "dist/KasaSetup-$Version-$Arch.exe"
        if ($LASTEXITCODE -ne 0) { throw "Kasa installer exceeds the download size budget or cannot be measured." }

        if ($env:GITHUB_ACTIONS -eq "true") {
            $smokeRoot = Join-Path $env:RUNNER_TEMP ("kasa-install-" + [Guid]::NewGuid().ToString("N"))
            $updateSmoke = Join-Path $smokeRoot "program"
            $profile = Join-Path $smokeRoot "fresh-roaming"
            $savedAppData = $env:APPDATA
            New-Item -ItemType Directory -Path $updateSmoke, $profile | Out-Null
            try {
                # Test a truly fresh install: no executable, no settings and no NVDA profile.
                $env:APPDATA = $profile
                $freshLog = Join-Path $smokeRoot "fresh-installer.log"
                $smokeArgs = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /KASAQUIETCHIME /KASAFOCUSSELFTEST /NOICONS /TASKS= /KASAVOICE="Microsoft" /KASARATE=2 /KASAVOLUME=80 /DIR="{0}" /LOG="{1}"' -f $updateSmoke, $freshLog
                $smoke = Start-Process -FilePath "dist/KasaSetup-$Version-$Arch.exe" -ArgumentList $smokeArgs -Wait -PassThru
                if ($smoke.ExitCode -ne 0) { throw "Fresh installer test returned $($smoke.ExitCode)." }
                if ((Get-Content -LiteralPath $freshLog -Raw) -notmatch 'Kasa installation progress: 100 percent') {
                    throw "Fresh installer did not complete its real installation progress."
                }
                if ((Get-Content -LiteralPath $freshLog -Raw) -notmatch 'Kasa installer focus self-test passed[.]') {
                    throw "Installer did not pass the real native setup control speech self-test."
                }
                if ((Get-Content -LiteralPath $freshLog -Raw) -notmatch 'Kasa NVDA compatibility offer self-test passed[.]') {
                    throw "Installer did not pass the real NVDA compatibility offer self-test."
                }
                $config = Join-Path $profile "KasaScreenReader\settings.json"
                if (Test-Path -LiteralPath $config) { throw "Fresh voice smoke test unexpectedly has saved settings." }
                $checkOutput = & (Join-Path $updateSmoke "KasaConsole.exe") --startup-voice-check
                if ($LASTEXITCODE -ne 0) { throw "Fresh installed Kasa failed startup voice check: $checkOutput" }
                $check = $checkOutput | Select-Object -Last 1 | ConvertFrom-Json
                if (-not $check.fresh_profile -or -not $check.setup_choices_present -or
                    $check.preferred_driver -ne "eloquence" -or $check.active_driver -ne "eloquence" -or
                    $check.preferred_voice -ne "Reed" -or $check.eloquence_runtime.source -ne "bundled" -or
                    -not $check.eloquence_runtime.available -or @($check.eloquence_runtime.missing_bundled_files).Count -ne 0) {
                    throw "Fresh installation did not start with Eloquent Reed: $checkOutput"
                }
                Write-Host "Fresh installed profile actually started Eloquent Reed: $checkOutput"
                # Now upgrade that installation and verify an existing explicit voice choice survives.
                New-Item -ItemType Directory -Path (Split-Path $config) -Force | Out-Null
                Set-Content -LiteralPath $config -Value '{"version":10,"speech_driver":"sapi5","welcomed":true}' -Encoding utf8NoBOM
                $updateLog = Join-Path $smokeRoot "update-installer.log"
                $smokeArgs = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /KASAQUIETCHIME /NOICONS /TASKS= /KASAVOICE="Microsoft" /KASARATE=2 /KASAVOLUME=80 /DIR="{0}" /LOG="{1}"' -f $updateSmoke, $updateLog
                $smoke = Start-Process -FilePath "dist/KasaSetup-$Version-$Arch.exe" -ArgumentList $smokeArgs -Wait -PassThru
                if ($smoke.ExitCode -ne 0) { throw "Silent installer test returned $($smoke.ExitCode)." }
                $output = Get-Content -LiteralPath $updateLog -Raw
                if ($output -notmatch 'Kasa update speech: Installing Kasa update[.]' -or
                    $output -notmatch 'Kasa update progress: [1-9]0 percent' -or
                    $output -notmatch 'Kasa update progress: 100 percent' -or
                    $output -notmatch 'Kasa update speech: Kasa update installed[.]') {
                    throw "Silent installer test did not record start, progress and completion."
                }
                $checkOutput = & (Join-Path $updateSmoke "KasaConsole.exe") --startup-voice-check
                if ($LASTEXITCODE -ne 0) { throw "Existing voice preference startup failed: $checkOutput" }
                $check = $checkOutput | Select-Object -Last 1 | ConvertFrom-Json
                if ($check.fresh_profile -or $check.preferred_driver -ne "sapi5" -or $check.active_driver -ne "sapi5") {
                    throw "Upgrade did not preserve the explicitly chosen Windows synthesizer: $checkOutput"
                }
                & (Join-Path $updateSmoke "KasaConsole.exe") --eloquence-self-test
                if ($LASTEXITCODE -ne 0) { throw "Installed Eloquence engine failed its independent PCM smoke test." }
                Write-Host "Silent installer verified fresh Eloquent startup, upgrade speech, saved voice and bundled Eloquence PCM."
            } finally {
                $env:APPDATA = $savedAppData
                Remove-Item -LiteralPath $smokeRoot -Recurse -Force
            }
        }
    } else {
        Write-Warning "Inno Setup 6 not found; skipping installer. Install with: winget install JRSoftware.InnoSetup"
    }
}
Write-Host "BUILD OK"
