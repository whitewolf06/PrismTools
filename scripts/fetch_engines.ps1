# Download portable FFmpeg (ffmpeg.exe, ffprobe.exe) and yt-dlp.exe into bin/
# Usage: .\scripts\fetch_engines.ps1 [-Force]
param(
    [switch]$Force
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = Split-Path -Parent $PSScriptRoot
$BinDir = Join-Path $Root "bin"
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

$FfmpegPath = Join-Path $BinDir "ffmpeg.exe"
$FfprobePath = Join-Path $BinDir "ffprobe.exe"
$YtDlpPath = Join-Path $BinDir "yt-dlp.exe"

# 1. yt-dlp.exe
if ($Force -or -not (Test-Path $YtDlpPath)) {
    Write-Host "==> Downloading yt-dlp 2026.12.12..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.exe" -OutFile $YtDlpPath -UseBasicParsing
    if ((Get-FileHash $YtDlpPath).Hash -ne "4ECF269CF8D492DF9A1E5C8B52658A2B531BB18CB7739045229707FA3D8C76B6") {
        throw "Unexpected yt-dlp hash"
    }
    Write-Host "    Saved $YtDlpPath" -ForegroundColor Green
} else {
    Write-Host "==> yt-dlp.exe already present." -ForegroundColor DarkGray
}

# 2. ffmpeg.exe & ffprobe.exe (portable Windows essentials build)
if ($Force -or -not (Test-Path $FfmpegPath) -or -not (Test-Path $FfprobePath)) {
    $TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("prismtools_ffmpeg_" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $TmpDir | Out-Null
    $ZipPath = Join-Path $TmpDir "ffmpeg.zip"

    $Url = "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip"
    Write-Host "==> Downloading FFmpeg 9.1 essentials..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri $Url -OutFile $ZipPath -UseBasicParsing
    if ((Get-FileHash $ZipPath).Hash -ne "B9BBBB3ACECE000CBEEC994F856649354E52C773807841E78908374B24D658FD") {
        throw "Unexpected FFmpeg archive hash"
    }

    Write-Host "==> Extracting ffmpeg.exe and ffprobe.exe..." -ForegroundColor Cyan
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $Zip = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        foreach ($Entry in $Zip.Entries) {
            if ($Entry.Name -ieq "ffmpeg.exe") {
                [System.IO.Compression.ZipFileExtensions]::ExtractToFile($Entry, $FfmpegPath, $true)
            } elseif ($Entry.Name -ieq "ffprobe.exe") {
                [System.IO.Compression.ZipFileExtensions]::ExtractToFile($Entry, $FfprobePath, $true)
            }
        }
    } finally {
        $Zip.Dispose()
        Remove-Item -Recurse -Force $TmpDir -ErrorAction SilentlyContinue
    }

    if (-not (Test-Path $FfmpegPath) -or -not (Test-Path $FfprobePath)) {
        throw "ffmpeg.exe or ffprobe.exe was not found inside downloaded archive."
    }
    Write-Host "    Saved ffmpeg.exe and ffprobe.exe to $BinDir" -ForegroundColor Green
} else {
    Write-Host "==> ffmpeg.exe and ffprobe.exe already present." -ForegroundColor DarkGray
}

Get-ChildItem $BinDir -Filter "*.exe" | Select-Object Name, @{N='SizeMB';E={[math]::Round($_.Length/1MB,1)}}
