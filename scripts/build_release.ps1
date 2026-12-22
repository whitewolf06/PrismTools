# Build PrismTools.exe, Portable Archive (PrismTools-vX.Y.Z-win64.zip),
# and Lightweight Online Web Installer (PrismTools-Setup.exe)
# Usage: .\scripts\build_release.ps1 [-SkipAppBuild]
param(
    [switch]$SkipAppBuild
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    throw "Virtual environment not found at $Py"
}

# Read APP_VERSION from app/config.py
$Version = & $Py -c "from app.config import APP_VERSION; print(APP_VERSION)"
$Version = $Version.Trim()
Write-Host "==> Building PrismTools v$Version..." -ForegroundColor Cyan

# Ensure PyInstaller is installed in .venv
& $Py -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "==> Installing PyInstaller into .venv..." -ForegroundColor Yellow
    & $Py -m pip install --upgrade pyinstaller
}

$AppDist = Join-Path $Root "dist\PrismTools"
if (-not $SkipAppBuild) {
    & $Py scripts/license_bundle.py prepare
    if ($LASTEXITCODE -ne 0) { throw "Could not prepare release notices and sources." }
    if (Test-Path $AppDist) { Remove-Item -Recurse -Force $AppDist }

    # 1. Build main PrismTools one-dir bundle (instant startup, zero temp unpack delay)
    Write-Host "==> Step 1/3: Building PrismTools.exe..." -ForegroundColor Cyan
    & $Py -m PyInstaller --noconfirm --clean scripts/prismtools.spec

    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build of PrismTools failed." }

    # Place bin/ and assets/ directly beside PrismTools.exe (avoids duplicating ffmpeg inside _internal/)
    if (Test-Path (Join-Path $AppDist "bin")) { Remove-Item -Recurse -Force (Join-Path $AppDist "bin") }
    if (Test-Path (Join-Path $AppDist "assets")) { Remove-Item -Recurse -Force (Join-Path $AppDist "assets") }
    New-Item -ItemType Directory -Force -Path (Join-Path $AppDist "bin") | Out-Null
    foreach ($engine in "ffmpeg.exe", "ffprobe.exe", "yt-dlp.exe") {
        Copy-Item -LiteralPath "bin/$engine" -Destination (Join-Path $AppDist "bin")
    }
    Copy-Item -Recurse -Force "assets" (Join-Path $AppDist "assets")
    Get-ChildItem -Path (Join-Path $AppDist "assets") -Filter "check_wk_*.png" -ErrorAction SilentlyContinue | Remove-Item -Force
    Get-ChildItem -Path (Join-Path $AppDist "assets") -Filter "chevron_wk_*.png" -ErrorAction SilentlyContinue | Remove-Item -Force
} else {
    Write-Host "==> Step 1/3: Skipped (-SkipAppBuild), reusing $AppDist" -ForegroundColor Yellow
}

Copy-Item -Recurse -Force "build/notices/*" -Destination $AppDist
& $Py scripts/license_bundle.py validate
if ($LASTEXITCODE -ne 0) { throw "Unexpected bundled components." }
& $Py scripts/license_bundle.py archive
if ($LASTEXITCODE -ne 0) { throw "Failed to pack source archive." }

# 2. Pack dist/PrismTools into portable archive dist/PrismTools-vX.Y.Z-win64.zip
$PortableName = "PrismTools-v$Version-win64.zip"
$PortableZip = Join-Path $Root "dist\$PortableName"
Write-Host "==> Step 2/3: Packaging $PortableName..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "dist" | Out-Null
if (Test-Path $PortableZip) { Remove-Item -Force $PortableZip }
& $Py -c "import os, zipfile; src = r'$AppDist'; dst = r'$PortableZip'; zf = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED, compresslevel=6); [zf.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, _, fs in os.walk(src) for f in fs]; zf.close(); print(f'Packed {os.path.getsize(dst)/1048576:.1f} MB -> {dst}')"
if ($LASTEXITCODE -ne 0) { throw "Packaging $PortableName failed." }

# 3. Build lightweight version-independent Online Web Installer: dist/PrismTools-Setup.exe
$SetupName = "PrismTools-Setup"
Write-Host "==> Step 3/3: Building lightweight online $SetupName.exe..." -ForegroundColor Cyan
& $Py -m PyInstaller --noconfirm scripts/installer.spec

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build of Setup failed." }

$SetupExe = Join-Path $Root "dist\$SetupName.exe"
$SetupSize = [math]::Round((Get-Item $SetupExe).Length / 1MB, 1)
$ZipSize = [math]::Round((Get-Item $PortableZip).Length / 1MB, 1)

Write-Host ""
Write-Host "BUILD COMPLETE!" -ForegroundColor Green
Write-Host "  App folder      : $AppDist"
Write-Host "  Online Setup    : $SetupExe ($SetupSize MB)"
Write-Host "  Portable Archive: $PortableZip ($ZipSize MB)"
Write-Host "  Upload both binaries and their source companion to GitHub Releases tag v$Version!"
