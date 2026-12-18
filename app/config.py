"""Core paths, settings persistence, and binary resolution."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

APP_NAME = "WhiteKit"
APP_VERSION = "1.0"

SHOT_FORMAT_OPTIONS = [
    ("png", "PNG (без потерь)"),
    ("jpg", "JPEG (компактный)"),
]

SHOT_NAMING_OPTIONS = [
    ("screenshot_ymd", "Screenshot_ГГГГ-ММ-ДД_ЧЧ-ММ-СС"),
    ("ru_dmy", "Скрин_ДД.ММ.ГГГГ_ЧЧ-ММ-СС"),
    ("compact_ymd", "ГГГГ-ММ-ДД_ЧЧ-ММ-СС"),
]

ACCENT_OPTIONS = [
    ("mint", "ShiftApp Mint"),
    ("cyan", "Fono Cyan"),
    ("blue", "WhiteVPN Blue"),
    ("indigo", "Legato Indigo"),
]

VIDEO_EXTENSIONS = {
    ".mp4",
    ".mkv",
    ".mov",
    ".avi",
    ".webm",
    ".flv",
    ".wmv",
    ".m4v",
    ".mpg",
    ".mpeg",
    ".ts",
    ".m2ts",
    ".3gp",
    ".ogv",
    ".vob",
    ".mts",
    ".asf",
}

AUDIO_EXTENSIONS = {
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".ogg",
    ".flac",
    ".opus",
    ".wma",
    ".oga",
}

MEDIA_EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS

BITRATE_OPTIONS = [128, 192, 256, 320]
QUALITY_OPTIONS = ["Лучшее", "1080p", "720p", "480p"]
BROWSER_COOKIES_OPTIONS = [
    ("none", "Не использовать"),
    ("chrome", "Chrome"),
    ("edge", "Edge"),
    ("firefox", "Firefox"),
]


def get_app_dir() -> Path:
    """Return the root directory of the application."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_bin_dir() -> Path:
    return get_app_dir() / "bin"


def get_assets_dir() -> Path:
    return get_app_dir() / "assets"


def get_settings_path() -> Path:
    return get_app_dir() / "settings.json"


def safe_is_dir(path: str | Path) -> bool:
    """Return True if path is an accessible directory, False on empty/OSError."""
    if not path:
        return False
    try:
        return Path(path).is_dir()
    except OSError:
        return False


def safe_is_file(path: str | Path) -> bool:
    """Return True if path is an accessible file, False on empty/OSError."""
    if not path:
        return False
    try:
        return Path(path).is_file()
    except OSError:
        return False


def get_default_downloads_dir() -> str:
    downloads = Path.home() / "Downloads"
    if safe_is_dir(downloads):
        return str(downloads)
    return str(Path.home())


def get_default_screenshots_dir() -> str:
    pictures = Path.home() / "Pictures"
    if safe_is_dir(pictures):
        return str(pictures / "Screenshots")
    downloads = Path.home() / "Downloads"
    if safe_is_dir(downloads):
        return str(downloads / "Screenshots")
    return str(Path.home() / "Screenshots")


def find_binary(name: str) -> Optional[Path]:
    """Find a binary in local bin/ directory first, then fall back to PATH."""
    bin_dir = get_bin_dir()
    candidates = [bin_dir / name]
    if sys.platform == "win32" and not name.lower().endswith(".exe"):
        candidates.insert(0, bin_dir / f"{name}.exe")

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    found = shutil.which(name)
    return Path(found) if found else None


def find_ffmpeg() -> Optional[Path]:
    return find_binary("ffmpeg.exe")


def find_ffprobe() -> Optional[Path]:
    return find_binary("ffprobe.exe")


def find_yt_dlp() -> Optional[Path]:
    return find_binary("yt-dlp.exe")


def find_js_runtime() -> Optional[tuple[str, Path]]:
    """Find an available JS runtime (deno or node) for yt-dlp YouTube extraction."""
    for runtime_name, exe_name in (("deno", "deno.exe"), ("node", "node.exe")):
        path = find_binary(exe_name) or find_binary(runtime_name)
        if path:
            return runtime_name, path
    return None


def get_subprocess_flags() -> int:
    """Return Windows creation flags that hide the console window."""
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW
    return 0


def kill_process_tree(process: subprocess.Popen) -> None:
    """Terminate a subprocess and all of its child processes cleanly on Windows."""
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=10,
                check=False,
            )
            return
        except Exception:
            pass
    try:
        process.terminate()
        process.wait(timeout=3)
    except Exception:
        try:
            process.kill()
        except Exception:
            pass


def make_unique_path(path: Path) -> Path:
    """Return a non-colliding file path by appending ' (1)', ' (2)', etc. if needed."""
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    parent = path.parent
    index = 1
    while True:
        candidate = parent / f"{stem} ({index}){suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def open_in_explorer(folder_or_file: str | Path, select_file: bool = False) -> bool:
    """Open a folder in Windows Explorer, optionally selecting a specific file."""
    target = Path(folder_or_file)
    if sys.platform == "win32":
        try:
            if select_file and target.is_file():
                subprocess.Popen(
                    ["explorer", f"/select,{os.path.normpath(str(target))}"],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return True
            folder = target if target.is_dir() else target.parent
            if folder.exists():
                os.startfile(str(folder))  # type: ignore[attr-defined]
                return True
        except Exception:
            return False
    return False


@dataclass
class AppSettings:
    # UI Theme ("dark" primary or "light") and accent ("mint" | "cyan" | "blue" | "indigo")
    ui_theme: str = "dark"
    ui_accent: str = "mint"

    # Tab 1: Video -> MP3
    mp3_bitrate: int = 192
    mp3_use_source_dir: bool = True
    mp3_custom_dir: str = ""

    # Tab 2: YouTube
    yt_mode: str = "video"  # "video" or "audio"
    yt_quality: str = "Лучшее"
    yt_audio_bitrate: int = 192
    yt_output_dir: str = ""
    yt_proxy: str = ""
    yt_cookies_browser: str = "none"

    # Tab 3: Audio Trimmer
    trim_bitrate: int = 192
    trim_use_source_dir: bool = True
    trim_custom_dir: str = ""
    trim_volume: int = 85

    # Tab 4: Screenshots
    shot_output_dir: str = ""
    shot_format: str = "png"  # "png" | "jpg"
    shot_naming: str = "screenshot_ymd"
    shot_after_capture: str = "toast"  # "toast" or "editor"
    shot_auto_save: bool = False
    shot_hide_window: bool = True
    shot_delay_sec: int = 0
    shot_hotkey_area: str = "alt+shift+s"
    shot_hotkey_full: str = "alt+shift+f"
    shot_tray_on_close: bool = True

    def normalized(self) -> "AppSettings":
        # Migrate legacy Legato theme ids gracefully to dark-first
        if self.ui_theme in ("legato-dark", "graphite"):
            self.ui_theme = "dark"
        elif self.ui_theme in ("legato", "white"):
            self.ui_theme = "dark"  # default to dark-first on redesign upgrade
        if self.ui_theme not in ("dark", "light"):
            self.ui_theme = "dark"
        valid_accents = {code for code, _ in ACCENT_OPTIONS}
        if self.ui_accent not in valid_accents:
            self.ui_accent = "mint"
        if self.mp3_bitrate not in BITRATE_OPTIONS:
            self.mp3_bitrate = 192
        if self.yt_audio_bitrate not in BITRATE_OPTIONS:
            self.yt_audio_bitrate = 192
        if self.trim_bitrate not in BITRATE_OPTIONS:
            self.trim_bitrate = 192
        if self.yt_quality not in QUALITY_OPTIONS:
            self.yt_quality = "Лучшее"
        if self.yt_mode not in ("video", "audio"):
            self.yt_mode = "video"
        valid_browsers = {code for code, _ in BROWSER_COOKIES_OPTIONS}
        if self.yt_cookies_browser not in valid_browsers:
            self.yt_cookies_browser = "none"
        if not self.yt_output_dir:
            self.yt_output_dir = get_default_downloads_dir()
        if not self.mp3_custom_dir:
            self.mp3_custom_dir = get_default_downloads_dir()
        if not self.trim_custom_dir:
            self.trim_custom_dir = get_default_downloads_dir()
        if not self.shot_output_dir:
            self.shot_output_dir = get_default_screenshots_dir()
        if self.shot_format not in ("png", "jpg"):
            self.shot_format = "png"
        valid_naming = {code for code, _ in SHOT_NAMING_OPTIONS}
        if self.shot_naming not in valid_naming:
            self.shot_naming = "screenshot_ymd"
        if self.shot_after_capture not in ("toast", "editor"):
            self.shot_after_capture = "toast"
        if self.shot_delay_sec not in (0, 3, 5):
            self.shot_delay_sec = 0
        self.trim_volume = max(0, min(100, int(self.trim_volume)))
        return self


def load_settings() -> AppSettings:
    path = get_settings_path()
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                known = {k: v for k, v in data.items() if k in AppSettings.__dataclass_fields__}
                return AppSettings(**known).normalized()
        except Exception:
            pass
    return AppSettings().normalized()


def save_settings(settings: AppSettings) -> None:
    path = get_settings_path()
    try:
        path.write_text(
            json.dumps(asdict(settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass
