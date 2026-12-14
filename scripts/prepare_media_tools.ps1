param(
    [Parameter(Mandatory=$true)][ValidateSet("x64","ARM64")][string]$Arch,
    [Parameter(Mandatory=$true)][string]$Destination
)
$ErrorActionPreference = "Stop"
$Destination = [IO.Path]::GetFullPath($Destination)
$work = Join-Path ([IO.Path]::GetTempPath()) ("kasa-media-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work,$Destination -Force | Out-Null

function Get-VerifiedFile([string]$Url, [string]$Hash, [string]$Path) {
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Path
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash -ne $Hash) {
        throw "Media tool checksum did not match: $Url"
    }
}

try {
    if ($Arch -eq "ARM64") {
        $ytAsset = "yt-dlp_arm64.exe"
        $ytHash = "3d672ebda85418e572033f6239c9f93f1c93b0db4f85460a84e62333e3e2a229"
        $denoAsset = "deno-aarch64-pc-windows-msvc.zip"
        $denoHash = "ff26a561821d20dde72a982a69d5db2dfc70cec75abdfdf620666f4f076d9d41"
        $ffAsset = "ffmpeg-n8.1.4-18-g22b33bc196-winarm64-lgpl-8.1.zip"
        $ffHash = "1dccb425c17b721bc86b19d2a0ef50e464a79a9efa5afd282008ae2c7f80253a"
    } else {
        $ytAsset = "yt-dlp.exe"
        $ytHash = "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6"
        $denoAsset = "deno-x86_64-pc-windows-msvc.zip"
        $denoHash = "efdeb5d780faba02b4af2dddaaae6b360c188f97f0e43774df56e0240b7aeade"
        $ffAsset = "ffmpeg-n8.1.4-18-g22b33bc196-win64-lgpl-8.1.zip"
        $ffHash = "22f12057983066623ab6d0e47be7ad640ec7a5fdda5d019be281686edde23682"
    }
    Get-VerifiedFile "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/$ytAsset" $ytHash (Join-Path $Destination "yt-dlp.exe")
    $denoZip = Join-Path $work "deno.zip"
    $ffZip = Join-Path $work "ffmpeg.zip"
    Get-VerifiedFile "https://github.com/denoland/deno/releases/download/v2.9.9/$denoAsset" $denoHash $denoZip
    Get-VerifiedFile "https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-12-13-12-49/$ffAsset" $ffHash $ffZip
    Expand-Archive -LiteralPath $denoZip -DestinationPath (Join-Path $work "deno")
    Expand-Archive -LiteralPath $ffZip -DestinationPath (Join-Path $work "ffmpeg")
    Copy-Item (Join-Path $work "deno/deno.exe") $Destination
    $ff = Get-ChildItem (Join-Path $work "ffmpeg") -Directory | Select-Object -First 1
    Copy-Item (Join-Path $ff.FullName "bin/*") $Destination
    Get-ChildItem $ff.FullName -File | Where-Object Name -Match 'license|copying|readme' |
        Copy-Item -Destination $Destination
    Copy-Item (Join-Path $PSScriptRoot "../browser/MEDIA_TOOLS.txt") $Destination
    & (Join-Path $Destination "yt-dlp.exe") --ignore-config --version
    if ($LASTEXITCODE -ne 0) { throw "Bundled downloader did not start." }
    $encoders = & (Join-Path $Destination "ffmpeg.exe") -hide_banner -encoders
    if ($LASTEXITCODE -ne 0 -or ($encoders -join "`n") -notmatch 'libmp3lame') {
        throw "Bundled FFmpeg has no MP3 encoder."
    }
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force
}
