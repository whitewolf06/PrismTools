# Build PrismTools.exe + Branded Single-File Windows Installer (PrismTools-Setup-vX.Y.Z.exe)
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

# Clean previous build outputs
$AppDist = Join-Path $Root "dist\PrismTools"
if (-not $SkipAppBuild) {
    if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
    if (Test-Path $AppDist) { Remove-Item -Recurse -Force $AppDist }

    # 1. Build main PrismTools one-dir bundle (instant startup, zero temp unpack delay)
    Write-Host "==> Step 1/3: Building PrismTools.exe..." -ForegroundColor Cyan
    & $Py -m PyInstaller `
        --noconfirm `
        --clean `
        --windowed `
        --onedir `
        --name "PrismTools" `
        --icon "assets\icon.ico" `
        main.py

    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build of PrismTools failed." }

    # Place bin/ and assets/ directly beside PrismTools.exe (avoids duplicating ffmpeg inside _internal/)
    if (Test-Path (Join-Path $AppDist "bin")) { Remove-Item -Recurse -Force (Join-Path $AppDist "bin") }
    if (Test-Path (Join-Path $AppDist "assets")) { Remove-Item -Recurse -Force (Join-Path $AppDist "assets") }
    Copy-Item -Recurse -Force "bin" (Join-Path $AppDist "bin")
    Copy-Item -Recurse -Force "assets" (Join-Path $AppDist "assets")
    Get-ChildItem -Path (Join-Path $AppDist "assets") -Filter "check_wk_*.png" -ErrorAction SilentlyContinue | Remove-Item -Force
    Get-ChildItem -Path (Join-Path $AppDist "assets") -Filter "chevron_wk_*.png" -ErrorAction SilentlyContinue | Remove-Item -Force
} else {
    Write-Host "==> Step 1/3: Skipped (-SkipAppBuild), reusing $AppDist" -ForegroundColor Yellow
}

# 2. Pack dist/PrismTools into build/payload.zip (via Python zipfile: faster & headless-safe)
Write-Host "==> Step 2/3: Packaging payload.zip..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "build" | Out-Null
$PayloadZip = Join-Path $Root "build\payload.zip"
if (Test-Path $PayloadZip) { Remove-Item -Force $PayloadZip }
& $Py -c "import os, zipfile; src = r'$AppDist'; dst = r'$PayloadZip'; zf = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED, compresslevel=6); [zf.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), src)) for r, _, fs in os.walk(src) for f in fs]; zf.close(); print(f'Packed {os.path.getsize(dst)/1048576:.1f} MB -> {dst}')"
if ($LASTEXITCODE -ne 0) { throw "Packaging payload.zip failed." }

# 3. Build single-file branded installer PrismTools-Setup-vX.Y.Z.exe
$SetupName = "PrismTools-Setup-v$Version"
Write-Host "==> Step 3/3: Building $SetupName.exe..." -ForegroundColor Cyan
& $Py -m PyInstaller `
    --noconfirm `
    --windowed `
    --onefile `
    --paths "." `
    --name $SetupName `
    --icon "assets\icon.ico" `
    --add-data "build\payload.zip;." `
    --add-data "assets;assets" `
    installer\prismtools_setup.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build of Setup failed." }

# Clean generated .spec files from repo root
Get-ChildItem -Path $Root -Filter "*.spec" -ErrorAction SilentlyContinue | Remove-Item -Force

$SetupExe = Join-Path $Root "dist\$SetupName.exe"
Write-Host ""
Write-Host "BUILD COMPLETE!" -ForegroundColor Green
Write-Host "  App folder : $AppDist"
Write-Host "  Installer  : $SetupExe"
Write-Host "  Upload $SetupName.exe to GitHub Releases tag v$Version for auto-updates!"
