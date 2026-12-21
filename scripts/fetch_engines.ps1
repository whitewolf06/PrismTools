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
    Write-Host "==> Downloading latest yt-dlp.exe..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe" -OutFile $YtDlpPath -UseBasicParsing
    Write-Host "    Saved $YtDlpPath" -ForegroundColor Green
} else {
    Write-Host "==> yt-dlp.exe already present." -ForegroundColor DarkGray
}

# 2. ffmpeg.exe & ffprobe.exe (portable Windows essentials build)
if ($Force -or -not (Test-Path $FfmpegPath) -or -not (Test-Path $FfprobePath)) {
    $TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("prismtools_ffmpeg_" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $TmpDir | Out-Null
    $ZipPath = Join-Path $TmpDir "ffmpeg.zip"

    $Urls = @(
        "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
    )
    $Downloaded = $false
    foreach ($u in $Urls) {
        try {
            Write-Host "==> Downloading FFmpeg from $u ..." -ForegroundColor Cyan
            Invoke-WebRequest -Uri $u -OutFile $ZipPath -UseBasicParsing
            if ((Test-Path $ZipPath) -and ((Get-Item $ZipPath).Length -gt 10MB)) {
                $Downloaded = $true
                break
            }
        } catch {
            Write-Host "    Failed ($u): $_" -ForegroundColor Yellow
        }
    }
    if (-not $Downloaded) {
        Remove-Item -Recurse -Force $TmpDir -ErrorAction SilentlyContinue
        throw "Failed to download portable FFmpeg archive from all mirrors."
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
