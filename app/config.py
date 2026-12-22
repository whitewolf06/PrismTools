"""Core paths, SemVer metadata, unified workspace storage rules, and binary resolution."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

APP_NAME = "PrismTools"
APP_VERSION = "0.20.4"
DEV_MODE = "--dev" in sys.argv and not getattr(sys, "frozen", False)
DEFAULT_UPDATE_REPO = "whitewolf06/PrismTools"

WORKSPACE_SUBDIRS: dict[str, str] = {
    "shots": "Screenshots",
    "rec": "Recordings",
    "img": "Images",
    "yt": "YouTube",
    "mp3": "MP3",
    "trim": "Clips",
}

# Toggleable optional modules: (key, icon_name, Russian title, short description)
OPTIONAL_MODULES: tuple[tuple[str, str, str, str], ...] = (
    ("shots", "shots", "Скриншоты и редактор", "Захват области и экрана, аннотации, библиотека"),
    ("video", "record", "Запись экрана", "Запись в MP4 и GIF"),
    ("compress", "video", "Сжатие видео", "Размер, качество, звук и GIF"),
    ("images", "images", "Конвертер изображений", "WebP, JPG, PNG, ICO 16..256, очистка EXIF"),
    ("yt", "youtube", "Мультисервисный загрузчик", "YouTube, VK, Rutube, SoundCloud, Twitch, TikTok"),
    ("mp3", "mp3", "Видео → MP3", "Пакетное извлечение аудио через FFmpeg"),
    ("trim", "trim", "Нарезка аудио", "Живой плеер со звуковой волной и экспортом клипов"),
    ("video_trim", "video_cut", "Нарезка видео", "Выбрать фрагмент и сохранить в MP4"),
    ("dev", "dev", "Dev-карман", "Офлайн Diff, JSON, JWT/Base64, пароли, хеши"),
    ("pipette", "pipette", "Пипетка цвета", "Мультимониторная лупа 11×11 и копирование HEX/RGB"),
)

OPTIONAL_MODULE_KEYS: frozenset[str] = frozenset(m[0] for m in OPTIONAL_MODULES)
MCP_TOOLS = ("compress", "video_trim", "mp3", "trim", "yt")
MCP_FOLDERS = ("workspace", "shots", "rec", "video", "img", "yt", "mp3", "trim")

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

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".gif",
    ".tif",
    ".tiff",
    ".ico",
}

MEDIA_EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS

BITRATE_OPTIONS = [128, 192, 256, 320]
QUALITY_OPTIONS = ["Лучшее", "1080p", "720p", "480p"]
PLAYLIST_PAUSES = (10, 15, 30, 60)
PLAYLIST_THRESHOLDS = (1, 5, 10, 20)
BROWSER_COOKIES_OPTIONS = [
    ("none", "Не использовать"),
    ("chrome", "Chrome"),
    ("edge", "Edge"),
    ("firefox", "Firefox"),
    ("file", "Файл cookies.txt"),
]


def get_app_dir() -> Path:
    """Return the root directory of the application."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_bin_dir() -> Path:
    return get_app_dir() / "bin"


def get_assets_dir() -> Path:
    beside = get_app_dir() / "assets"
    if beside.is_dir():
        return beside
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "assets"
        if bundled.is_dir():
            return bundled
    return beside


def get_settings_path() -> Path:
    return get_app_dir() / ("settings.dev.json" if DEV_MODE else "settings.json")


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


def get_default_workspace_root() -> str:
    """Suggested default unified PrismTools workspace directory."""
    docs = Path.home() / "Documents"
    if safe_is_dir(docs):
        return str(docs / "PrismTools")
    downloads = Path.home() / "Downloads"
    if safe_is_dir(downloads):
        return str(downloads / "PrismTools")
    return str(Path.home() / "PrismTools")


def get_default_downloads_dir() -> str:
    downloads = Path.home() / "Downloads"
    if safe_is_dir(downloads):
        return str(downloads)
    return str(Path.home())


def get_default_screenshots_dir() -> str:
    return str(Path(get_default_workspace_root()) / WORKSPACE_SUBDIRS["shots"])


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
            result = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=3,
                check=False,
            )
            if result.returncode == 0 or process.poll() is not None:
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


def _win_select_in_explorer(norm_file_path: str) -> bool:
    """Open Windows Explorer and highlight a specific file via native Win32 SHOpenFolderAndSelectItems.

    Avoids the notorious `explorer.exe "/select,path with spaces"` quoting bug that makes
    Windows Explorer silently fall back to the Documents folder.
    """
    import ctypes
    from ctypes import wintypes

    try:
        ole32 = ctypes.windll.ole32
        shell32 = ctypes.windll.shell32

        shell32.ILCreateFromPathW.argtypes = [wintypes.LPCWSTR]
        shell32.ILCreateFromPathW.restype = ctypes.c_void_p
        shell32.SHOpenFolderAndSelectItems.argtypes = [
            ctypes.c_void_p,
            wintypes.UINT,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        shell32.SHOpenFolderAndSelectItems.restype = ctypes.c_long
        shell32.ILFree.argtypes = [ctypes.c_void_p]
        shell32.ILFree.restype = None

        hr_co = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
        should_uninit = hr_co in (0, 1)  # S_OK or S_FALSE
        pidl = None
        try:
            pidl = shell32.ILCreateFromPathW(norm_file_path)
            if not pidl:
                return False
            hr = shell32.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
            return hr == 0
        finally:
            if pidl:
                shell32.ILFree(pidl)
            if should_uninit:
                ole32.CoUninitialize()
    except Exception:
        return False


def open_file_default(file_path: str | Path) -> bool:
    """Open a local file in the default Windows application (video player, audio player, etc.)."""
    if not file_path:
        return False
    target = Path(file_path)
    if not safe_is_file(target):
        return False
    if sys.platform == "win32":
        try:
            os.startfile(os.path.normpath(str(target.resolve())))  # type: ignore[attr-defined]
            return True
        except Exception:
            return False
    return False


def open_in_explorer(folder_or_file: str | Path, select_file: bool = False) -> bool:
    """Open a folder in Windows Explorer, optionally selecting a specific file reliably."""
    if not isinstance(folder_or_file, (str, Path)) or not str(folder_or_file).strip():
        return False
    target = Path(os.path.normpath(os.path.expanduser(str(folder_or_file).strip())))
    if sys.platform == "win32":
        try:
            if select_file:
                if not safe_is_file(target):
                    return False
                norm_file = os.path.normpath(str(target.resolve()))
                if _win_select_in_explorer(norm_file):
                    return True
                # Raw-string fallback keeping `/select,` unquoted and quoting ONLY the path
                subprocess.Popen(f'explorer.exe /select,"{norm_file}"', creationflags=get_subprocess_flags())
                return True

            # Only an existing file may implicitly open its containing directory.
            folder = target.parent if safe_is_file(target) else target
            if safe_is_dir(folder):
                norm_dir = os.path.normpath(str(folder.resolve()))
                try:
                    os.startfile(norm_dir)  # type: ignore[attr-defined]
                    return True
                except OSError:
                    subprocess.Popen(["explorer.exe", norm_dir], creationflags=get_subprocess_flags())
                    return True
        except Exception:
            return False
    return False


def ensure_and_open_dir(folder_path: str | Path) -> bool:
    """Normalize, ensure directory exists, and open it in Windows Explorer."""
    if not folder_path:
        return False
    raw = str(folder_path).strip()
    if not raw:
        return False
    target = Path(os.path.normpath(os.path.expanduser(raw)))
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    if safe_is_dir(target):
        return open_in_explorer(target)
    return False


@dataclass
class AppSettings:
    # UI Theme ("dark" primary or "light"), accent ("mint" | "cyan" | "blue" | "indigo"), language ("auto" | "ru" | "en")
    ui_theme: str = "dark"
    ui_accent: str = "mint"
    ui_language: str = "auto"

    # Unified WhiteKit workspace root + onboarding flag
    workspace_root: str = ""
    workspace_configured: bool = False

    # Video -> MP3
    mp3_bitrate: int = 192
    mp3_output_mode: str = "workspace"  # "workspace" | "source" | "custom"
    mp3_use_source_dir: bool = False  # kept for legacy settings compatibility
    mp3_custom_dir: str = ""

    # YouTube
    yt_mode: str = "video"  # "video" or "audio"
    yt_quality: str = "Лучшее"
    yt_audio_bitrate: int = 192
    yt_use_custom_dir: bool = False
    yt_output_dir: str = ""  # custom override path when yt_use_custom_dir=True
    yt_proxy: str = ""
    yt_cookies_browser: str = "none"
    yt_cookies_file: str = ""
    yt_cookie_consent: str = "none"
    yt_playlist_pause: int = 10
    yt_playlist_confirm: int = 20

    # Audio Trimmer
    trim_bitrate: int = 192
    trim_output_mode: str = "workspace"  # "workspace" | "source" | "custom"
    trim_use_source_dir: bool = False  # kept for legacy settings compatibility
    trim_custom_dir: str = ""
    trim_volume: int = 85

    # Screenshots
    shot_use_custom_dir: bool = False
    shot_output_dir: str = ""  # custom override path when shot_use_custom_dir=True
    shot_format: str = "png"  # "png" | "jpg"
    shot_naming: str = "screenshot_ymd"
    shot_view_mode: str = "grid"  # "list" | "grid" | "large"
    shot_after_capture: str = "toast"  # "toast" or "editor"
    shot_auto_save: bool = False
    shot_hide_window: bool = True
    shot_delay_sec: int = 0
    shot_hotkey_area: str = "alt+shift+s"
    shot_hotkey_full: str = "alt+shift+f"
    picker_hotkey: str = "alt+shift+c"
    rec_hotkey: str = "alt+shift+r"
    recent_colors: list[str] = field(default_factory=list)
    shot_tray_on_close: bool = True

    # Screen Recorder & Video Studio
    rec_use_custom_dir: bool = False
    rec_output_dir: str = ""
    rec_format: str = "mp4"  # "mp4" | "gif"
    rec_fps: int = 30
    rec_draw_mouse: bool = True
    rec_audio_system: bool = True
    rec_audio_mic: bool = False
    rec_mic_device: str = "default"
    video_output_mode: str = "workspace"  # "workspace" | "source" | "custom"
    video_custom_dir: str = ""

    # Image Converter / Optimizer
    img_format: str = "webp"  # "webp" | "jpg" | "png" | "ico"
    img_quality: int = 85
    img_output_mode: str = "workspace"  # "workspace" | "source" | "custom"
    img_custom_dir: str = ""
    img_strip_exif: bool = True

    # Auto-updater (GitHub Releases "owner/repo")
    update_repo: str = DEFAULT_UPDATE_REPO
    update_auto_check: bool = True

    # MCP permissions are opt-in and independent of the desktop module layout.
    mcp_enabled: bool = False
    mcp_tools: list[str] = field(default_factory=lambda: list(MCP_TOOLS))
    mcp_folders: list[str] = field(default_factory=lambda: list(MCP_FOLDERS))

    # Optional module visibility (empty = all modules enabled by default)
    disabled_modules: list[str] = field(default_factory=list)

    def is_module_enabled(self, key: str) -> bool:
        if key not in OPTIONAL_MODULE_KEYS:
            return True
        return key not in self.disabled_modules

    def set_module_enabled(self, key: str, enabled: bool) -> None:
        if key not in OPTIONAL_MODULE_KEYS:
            return
        cur = [k for k in self.disabled_modules if k in OPTIONAL_MODULE_KEYS]
        if enabled:
            cur = [k for k in cur if k != key]
        elif key not in cur:
            cur.append(key)
        self.disabled_modules = cur

    def set_enabled_modules(self, enabled_keys: set[str]) -> None:
        self.disabled_modules = [
            m[0] for m in OPTIONAL_MODULES if m[0] not in enabled_keys
        ]

    # ---------- Resolved Effective Tool Directories ----------
    @staticmethod
    def _clean_dir(path_str: str) -> str:
        raw = (path_str or "").strip()
        if not raw:
            return ""
        return os.path.normpath(os.path.expanduser(raw))

    def get_workspace_root(self) -> str:
        return self._clean_dir(self.workspace_root) or self._clean_dir(get_default_workspace_root())

    def get_workspace_subdir(self, category: str) -> str:
        root = Path(self.get_workspace_root())
        sub = WORKSPACE_SUBDIRS.get(category, category)
        return os.path.normpath(str(root / sub))

    def get_shots_dir(self) -> str:
        if self.shot_use_custom_dir and self.shot_output_dir.strip():
            return self._clean_dir(self.shot_output_dir)
        return self.get_workspace_subdir("shots")

    def get_recordings_dir(self) -> str:
        if self.rec_use_custom_dir and self.rec_output_dir.strip():
            return self._clean_dir(self.rec_output_dir)
        return self.get_workspace_subdir("rec")

    def get_video_out_dir(self) -> str:
        """Return effective target folder for Video Compress/Trim when mode != 'source'."""
        if self.video_output_mode == "custom" and self.video_custom_dir.strip():
            return self._clean_dir(self.video_custom_dir)
        return self.get_recordings_dir()

    def get_images_dir(self) -> str:
        """Return effective target folder for Image Converter when mode != 'source'."""
        if self.img_output_mode == "custom" and self.img_custom_dir.strip():
            return self._clean_dir(self.img_custom_dir)
        return self.get_workspace_subdir("img")

    def get_youtube_dir(self) -> str:
        if self.yt_use_custom_dir and self.yt_output_dir.strip():
            return self._clean_dir(self.yt_output_dir)
        return self.get_workspace_subdir("yt")

    def get_mp3_dir(self) -> str:
        """Return effective target folder for MP3 when mode != 'source'."""
        if self.mp3_output_mode == "custom" and self.mp3_custom_dir.strip():
            return self._clean_dir(self.mp3_custom_dir)
        return self.get_workspace_subdir("mp3")

    def get_trim_dir(self) -> str:
        """Return effective target folder for Audio Trim when mode != 'source'."""
        if self.trim_output_mode == "custom" and self.trim_custom_dir.strip():
            return self._clean_dir(self.trim_custom_dir)
        return self.get_workspace_subdir("trim")

    def get_category_dir(self, category: str) -> str:
        """Canonical directory resolver for any tool category or 'workspace'."""
        mapping = {
            "workspace": self.get_workspace_root,
            "shots": self.get_shots_dir,
            "rec": self.get_recordings_dir,
            "video": self.get_video_out_dir,
            "img": self.get_images_dir,
            "yt": self.get_youtube_dir,
            "mp3": self.get_mp3_dir,
            "trim": self.get_trim_dir,
        }
        fn = mapping.get(category, self.get_workspace_root)
        return fn()

    def ensure_workspace_folders(self) -> list[str]:
        """Create workspace root and all reserved tool category folders (best-effort)."""
        created: list[str] = []
        root = Path(self.get_workspace_root())
        for sub in WORKSPACE_SUBDIRS.values():
            target = root / sub
            try:
                target.mkdir(parents=True, exist_ok=True)
                created.append(os.path.normpath(str(target)))
            except OSError:
                pass
        return created

    def apply_workspace_root(self, new_root: str, reset_overrides: bool = False) -> None:
        """Set workspace root, optionally switch all tools to use it, and create category folders."""
        cleaned = self._clean_dir(new_root) or self._clean_dir(get_default_workspace_root())
        self.workspace_root = cleaned
        self.workspace_configured = True
        if reset_overrides:
            self.shot_use_custom_dir = False
            self.rec_use_custom_dir = False
            self.yt_use_custom_dir = False
            self.mp3_output_mode = "workspace"
            self.mp3_use_source_dir = False
            self.trim_output_mode = "workspace"
            self.trim_use_source_dir = False
            self.video_output_mode = "workspace"
            self.img_output_mode = "workspace"

        # Keep non-custom cached paths aligned with the new workspace root
        # so stale default paths (e.g. Documents\PrismTools) never linger.
        if not self.shot_use_custom_dir:
            self.shot_output_dir = self.get_workspace_subdir("shots")
        if not self.rec_use_custom_dir:
            self.rec_output_dir = self.get_workspace_subdir("rec")
        if self.video_output_mode != "custom":
            self.video_custom_dir = self.get_workspace_subdir("rec")
        if self.img_output_mode != "custom":
            self.img_custom_dir = self.get_workspace_subdir("img")
        if not self.yt_use_custom_dir:
            self.yt_output_dir = self.get_workspace_subdir("yt")
        if self.mp3_output_mode != "custom":
            self.mp3_custom_dir = self.get_workspace_subdir("mp3")
        if self.trim_output_mode != "custom":
            self.trim_custom_dir = self.get_workspace_subdir("trim")

        self.ensure_workspace_folders()

    def normalized(self) -> "AppSettings":
        self.mcp_enabled = self.mcp_enabled is True
        self.mcp_tools = [k for k in MCP_TOOLS if isinstance(self.mcp_tools, list) and k in self.mcp_tools]
        self.mcp_folders = [k for k in MCP_FOLDERS if isinstance(self.mcp_folders, list) and k in self.mcp_folders]
        # Migrate legacy Legato theme ids gracefully to dark-first
        if self.ui_theme in ("legato-dark", "graphite", "legato", "white"):
            self.ui_theme = "dark"
        if self.ui_theme not in ("dark", "light"):
            self.ui_theme = "dark"
        valid_accents = {code for code, _ in ACCENT_OPTIONS}
        if self.ui_accent not in valid_accents:
            self.ui_accent = "mint"
        if self.ui_language not in ("auto", "ru", "en"):
            self.ui_language = "auto"

        self.workspace_root = self._clean_dir(self.workspace_root) or self._clean_dir(get_default_workspace_root())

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

        if self.mp3_output_mode not in ("workspace", "source", "custom"):
            self.mp3_output_mode = "source" if self.mp3_use_source_dir else "workspace"
        self.mp3_use_source_dir = self.mp3_output_mode == "source"

        if self.trim_output_mode not in ("workspace", "source", "custom"):
            self.trim_output_mode = "source" if self.trim_use_source_dir else "workspace"
        self.trim_use_source_dir = self.trim_output_mode == "source"

        valid_browsers = {code for code, _ in BROWSER_COOKIES_OPTIONS}
        # Legacy profiles never saw the account-risk warning. Do not inherit consent.
        if (not isinstance(self.yt_cookies_browser, str) or self.yt_cookies_browser not in valid_browsers
                or self.yt_cookie_consent != self.yt_cookies_browser):
            self.yt_cookies_browser = "none"
            self.yt_cookie_consent = "none"
        if self.yt_playlist_pause not in PLAYLIST_PAUSES:
            self.yt_playlist_pause = 10
        if self.yt_playlist_confirm not in PLAYLIST_THRESHOLDS:
            self.yt_playlist_confirm = 20

        self.yt_output_dir = self._clean_dir(self.yt_output_dir) or self.get_workspace_subdir("yt")
        self.mp3_custom_dir = self._clean_dir(self.mp3_custom_dir) or self.get_workspace_subdir("mp3")
        self.trim_custom_dir = self._clean_dir(self.trim_custom_dir) or self.get_workspace_subdir("trim")
        self.shot_output_dir = self._clean_dir(self.shot_output_dir) or self.get_workspace_subdir("shots")
        self.rec_output_dir = self._clean_dir(self.rec_output_dir) or self.get_workspace_subdir("rec")
        self.video_custom_dir = self._clean_dir(self.video_custom_dir) or self.get_workspace_subdir("rec")
        if self.rec_format not in ("mp4", "gif"):
            self.rec_format = "mp4"
        if self.rec_fps not in (15, 24, 30, 60):
            self.rec_fps = 30
        if not self.rec_mic_device or not isinstance(self.rec_mic_device, str):
            self.rec_mic_device = "default"
        if self.video_output_mode not in ("workspace", "source", "custom"):
            self.video_output_mode = "workspace"
        if not self.img_custom_dir:
            self.img_custom_dir = self.get_workspace_subdir("img")
        if self.img_format not in ("webp", "jpg", "png", "ico"):
            self.img_format = "webp"
        self.img_quality = max(40, min(100, int(self.img_quality)))
        if self.img_output_mode not in ("workspace", "source", "custom"):
            self.img_output_mode = "workspace"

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
        if not isinstance(self.recent_colors, list):
            self.recent_colors = []
        self.recent_colors = [str(c).lower() for c in self.recent_colors if isinstance(c, str) and c.startswith("#")][:12]
        return self


def load_settings() -> AppSettings:
    path = get_settings_path()
    first_dev_run = DEV_MODE and not safe_is_file(path)
    if first_dev_run:
        path = get_app_dir() / "settings.json"
    if safe_is_file(path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                known = {k: v for k, v in data.items() if k in AppSettings.__dataclass_fields__}
                # Graceful migration from v0.4.x settings without workspace fields
                if "workspace_configured" not in data:
                    if "mp3_output_mode" not in data:
                        known["mp3_output_mode"] = (
                            "source" if data.get("mp3_use_source_dir", True) else "custom"
                        )
                    if "trim_output_mode" not in data:
                        known["trim_output_mode"] = (
                            "source" if data.get("trim_use_source_dir", True) else "custom"
                        )
                    if "yt_use_custom_dir" not in data and data.get("yt_output_dir"):
                        known["yt_use_custom_dir"] = True
                    if "shot_use_custom_dir" not in data and data.get("shot_output_dir"):
                        known["shot_use_custom_dir"] = True
                if not known.get("update_repo"):
                    known["update_repo"] = DEFAULT_UPDATE_REPO
                if first_dev_run:
                    known["yt_cookie_consent"] = "none"
                    known["disabled_modules"] = []
                    known["update_auto_check"] = False
                    known["mcp_enabled"] = False
                return AppSettings(**known).normalized()
        except Exception:
            pass
    defaults = AppSettings()
    if DEV_MODE:
        defaults.update_auto_check = False
    return defaults.normalized()


def save_settings(settings: AppSettings) -> bool:
    path = get_settings_path()
    try:
        path.write_text(
            json.dumps(asdict(settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return True
    except Exception:
        return False
