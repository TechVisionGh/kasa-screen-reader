<#
.SYNOPSIS
    Builds Kasa Screen Reader for Windows (x64 or ARM64): tests, two executables, optional installer.
.DESCRIPTION
    Requires Windows 10/11 and Python 3.10+ on PATH. Installs build dependencies into a local .venv.
    Produces:
      dist\KasaScreenReader\KasaScreenReader.exe          (windowed screen reader)
      dist\KasaScreenReader\KasaConsole.exe   (same program with a console, for --diag / --say)
      dist\KasaSetup-<version>.exe           (if Inno Setup 6 is installed)
#>
param(
    [ValidateSet("x64", "ARM64")]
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
Write-Host "Building Kasa Screen Reader v$Version ($Arch) in $(Get-Location)"

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create virtual environment with $Python." }
}
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip --quiet
& $py -m pip install --quiet "comtypes>=1.4.0" "pywin32>=306" "pyinstaller>=6.0" "pypdf>=6,<7" "opencv-python-headless>=4.8,<5" "onnxruntime>=1.20,<2" "tokenizers>=0.21,<1"
if ($LASTEXITCODE -ne 0) { throw "Dependency install failed." }

# Unit tests before packaging
$env:PYTHONPATH = "src"
& $py -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed; aborting Windows build." }

# Pre-generate the UI Automation COM wrapper so the frozen app does not need to write it at runtime
& $py -c "import comtypes.client as c; c.GetModule('UIAutomationCore.dll'); print('UIA typelib wrapper ready')"
if ($LASTEXITCODE -ne 0) { throw "Could not generate UI Automation wrapper." }

& $py scripts/prepare_handwriting.py build/handwriting-model
if ($LASTEXITCODE -ne 0) { throw "Could not stage the verified handwriting model." }

$common = @(
    "--noconfirm", "--clean",
    "--paths", "src",
    "--collect-submodules", "comtypes.gen",
    "--hidden-import", "win32com.client",
    "--hidden-import", "pythoncom",
    "--collect-binaries", "onnxruntime",
    "--add-data", "build\handwriting-model;handwriting_model",
    "--add-data", "docs;docs",
    "--add-data", "src\kasa_sr\speech\dictionaries;kasa_sr\speech\dictionaries",
    "--add-data", "src\kasa_sr\speech\emoji_names.json;kasa_sr\speech"
)

& $py -m PyInstaller @common --windowed --name "KasaScreenReader" "packaging\kasa_launcher.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (windowed) failed." }
& $py -m PyInstaller @common --console --name "KasaConsole" --distpath "build\console-dist" "packaging\kasa_launcher.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (console) failed." }
Copy-Item "build\console-dist\KasaConsole\KasaConsole.exe" "dist\KasaScreenReader\" -Force

$browserRuntime = if ($Arch -eq "ARM64") { "win-arm64" } else { "win-x64" }
& dotnet publish "browser/KasaBrowser.csproj" -c Release -r $browserRuntime --self-contained true -o "dist/KasaScreenReader/Browser"
if ($LASTEXITCODE -ne 0) { throw "Kasa Browser build failed." }
& dotnet publish "launcher/KasaHotkey.csproj" -c Release -r $browserRuntime --self-contained true -o "dist/KasaScreenReader/Browser"
if ($LASTEXITCODE -ne 0) { throw "Kasa hotkey launcher build failed." }
$hotkeyTest = Start-Process -FilePath "dist/KasaScreenReader/Browser/KasaHotkey.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($hotkeyTest.ExitCode -ne 0) { throw "The packaged Kasa launcher could not register Ctrl+Alt+K or locate Kasa." }
& "./scripts/prepare_media_tools.ps1" -Arch $Arch -Destination "dist/KasaScreenReader/Browser/MediaTools"
$mediaTest = Start-Process -FilePath "dist/KasaScreenReader/Browser/KasaBrowser.exe" -ArgumentList "--media-self-test" -Wait -PassThru
if ($mediaTest.ExitCode -ne 0) { throw "Kasa Browser media self-test failed." }
if ($env:GITHUB_ACTIONS -eq "true") {
    $browserLog = Join-Path $env:RUNNER_TEMP "kasa-webview-smoke.log"
    $browserArgs = '--browser-self-test "{0}"' -f $browserLog
    $browserTest = Start-Process -FilePath "dist/KasaScreenReader/Browser/KasaBrowser.exe" -ArgumentList $browserArgs -Wait -PassThru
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
& "dist\KasaScreenReader\KasaConsole.exe" --document-self-test
if ($LASTEXITCODE -ne 0) { throw "Frozen build failed offline handwriting recognition." }

if (-not $SkipInstaller) {
    $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($Iscc) {
        & $py -c "from pathlib import Path; from kasa_sr.speech.earcons import ensure_sound; folder=Path('build/setup-sounds'); ensure_sound(folder, 'exit').replace(folder/'kasa-exit.wav')"
        if ($LASTEXITCODE -ne 0) { throw "Could not generate the installer shutdown tone." }
        & $Iscc /DMyAppVersion=$Version /DMyArch=$Arch "installer\kasa_sr.iss"
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }

        if ($env:GITHUB_ACTIONS -eq "true") {
            $updateSmoke = Join-Path $env:RUNNER_TEMP ("kasa-update-" + [Guid]::NewGuid().ToString("N"))
            New-Item -ItemType Directory -Path $updateSmoke | Out-Null
            try {
                New-Item -ItemType File -Path (Join-Path $updateSmoke "KasaScreenReader.exe") | Out-Null
                $updateLog = Join-Path $updateSmoke "installer.log"
                $smokeArgs = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /KASAQUIETCHIME /NOICONS /TASKS= /DIR="{0}" /LOG="{1}"' -f $updateSmoke, $updateLog
                $smoke = Start-Process -FilePath "dist/KasaSetup-$Version-$Arch.exe" -ArgumentList $smokeArgs -Wait -PassThru
                if ($smoke.ExitCode -ne 0) { throw "Silent installer test returned $($smoke.ExitCode)." }
                $output = Get-Content -LiteralPath $updateLog -Raw
                if ($output -notmatch 'Kasa update speech: Installing the Kasa update' -or
                    $output -notmatch 'Kasa update speech: Installing[.] [1-9]0 percent' -or
                    $output -notmatch 'Kasa update speech: 100 percent') {
                    throw "Silent installer test did not record start, progress and completion speech."
                }
                Write-Host "Silent installer verified the update speech events."
            } finally {
                Remove-Item -LiteralPath $updateSmoke -Recurse -Force
            }
        }
    } else {
        Write-Warning "Inno Setup 6 not found; skipping installer. Install with: winget install JRSoftware.InnoSetup"
    }
}
Write-Host "BUILD OK"
