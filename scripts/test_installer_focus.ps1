# Fast compile/test of the x64 installer script using an isolated throwaway payload.
# Run on a fresh Windows Actions runner only. Full release packaging still tests real binaries.
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force dist/KasaScreenReader/Secure, build/setup-sounds | Out-Null
Set-Content dist/KasaScreenReader/KasaScreenReader.exe 'disposable installer-test payload' -Encoding ascii
Set-Content dist/KasaScreenReader/Secure/KasaSecureReader.exe 'not executed' -Encoding ascii
Set-Content dist/KasaScreenReader/Secure/secure_version.txt '0.0.0' -Encoding ascii
python -c "import wave; w=wave.open('build/setup-sounds/kasa-exit.wav','wb'); w.setparams((1,2,16000,0,'NONE','not compressed')); w.writeframes(bytes(320)); w.close()"
if ($LASTEXITCODE -ne 0) { throw 'Could not create installer test tone' }
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup not found' }
python scripts/generate_nvda_setup_include.py
if ($LASTEXITCODE -ne 0) { throw 'Could not generate shared NVDA compatibility repair' }
& $iscc /DMyAppVersion=0.0.0 /DMyArch=x64 installer/kasa_sr.iss
if ($LASTEXITCODE -ne 0) { throw 'Installer script failed to compile' }
$root = Join-Path $env:RUNNER_TEMP ("kasa-focus-" + [Guid]::NewGuid().ToString("N"))
$log = Join-Path $root 'focus.log'
New-Item -ItemType Directory -Path $root | Out-Null
$smokeArgs = '/CURRENTUSER /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOICONS /TASKS= /KASAFOCUSSELFTEST /DIR="{0}" /LOG="{1}"' -f (Join-Path $root 'program'), $log
$test = Start-Process -FilePath 'dist/KasaSetup-0.0.0-x64.exe' -ArgumentList $smokeArgs -Wait -PassThru
$report = Get-Content -LiteralPath $log -Raw
if ($test.ExitCode -ne 0 -or $report -notmatch 'Kasa installer focus self-test passed[.]' -or $report -notmatch 'Kasa NVDA compatibility offer self-test passed[.]') {
  Write-Host $report
  throw "Installer native control smoke failed: $($test.ExitCode)"
}
Write-Host 'Native installer control descriptions and NVDA compatibility offer passed.'
