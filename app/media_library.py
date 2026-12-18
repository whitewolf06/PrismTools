"""Cross-tool Media Library service syncing YouTube, MP3, Audio Clips, and Screenshots across WhiteKit."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from .config import (
    AUDIO_EXTENSIONS,
    MEDIA_EXTENSIONS,
    VIDEO_EXTENSIONS,
    AppSettings,
    safe_is_dir,
    safe_is_file,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}

CATEGORY_LABELS: dict[str, str] = {
    "yt": "YouTube",
    "mp3": "MP3",
    "trim": "Нарезка",
    "shots": "Скриншоты",
}


def format_file_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} Б"
    kb = num_bytes / 1024.0
    if kb < 1024.0:
        return f"{kb:.0f} КБ"
    mb = kb / 1024.0
    if mb < 1024.0:
        return f"{mb:.1f} МБ"
    return f"{mb / 1024.0:.2f} ГБ"


@dataclass
class MediaItem:
    path: Path
    name: str
    category: str  # "yt" | "mp3" | "trim" | "shots"
    category_label: str
    is_video: bool
    is_audio: bool
    size_bytes: int
    mtime: float


def _norm_key(p: Path) -> str:
    try:
        return str(p.resolve()).lower()
    except OSError:
        return str(p).lower()


def _scan_dir_items(
    folder_str: str,
    category: str,
    allowed_exts: set[str],
    limit: int = 40,
) -> list[MediaItem]:
    if not safe_is_dir(folder_str):
        return []
    folder = Path(folder_str)
    found: list[tuple[float, int, Path]] = []
    try:
        for entry in folder.iterdir():
            try:
                if not entry.is_file():
                    continue
                ext = entry.suffix.lower()
                if ext not in allowed_exts:
                    continue
                st = entry.stat()
                found.append((st.st_mtime, st.st_size, entry))
            except OSError:
                continue
    except OSError:
        return []

    found.sort(key=lambda t: t[0], reverse=True)
    label = CATEGORY_LABELS.get(category, category)
    items: list[MediaItem] = []
    for mtime, size_bytes, p in found[:limit]:
        ext = p.suffix.lower()
        items.append(
            MediaItem(
                path=p,
                name=p.name,
                category=category,
                category_label=label,
                is_video=ext in VIDEO_EXTENSIONS,
                is_audio=ext in AUDIO_EXTENSIONS,
                size_bytes=size_bytes,
                mtime=mtime,
            )
        )
    return items


class MediaLibraryService(QObject):
    """Lightweight cross-tool media index so YouTube, MP3, Trim, and Overview stay seamlessly synced."""

    library_changed = Signal()

    def __init__(self, settings: AppSettings, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        # Recent files created during this session (captures files saved outside workspace too!)
        self._session_files: list[tuple[str, Path]] = []

    def register_file(self, category: str, file_path: str) -> None:
        """Record a newly produced file and notify all tools to refresh their library lists."""
        if not file_path:
            return
        p = Path(file_path)
        if not safe_is_file(p):
            return
        key = _norm_key(p)
        self._session_files = [
            (cat, existing) for cat, existing in self._session_files if _norm_key(existing) != key
        ]
        self._session_files.insert(0, (category, p))
        if len(self._session_files) > 50:
            self._session_files.pop()
        self.library_changed.emit()

    def notify_changed(self) -> None:
        self.library_changed.emit()

    def _session_items_for(self, categories: set[str], allowed_exts: set[str]) -> list[MediaItem]:
        out: list[MediaItem] = []
        for cat, p in self._session_files:
            if cat not in categories:
                continue
            if not safe_is_file(p):
                continue
            ext = p.suffix.lower()
            if ext not in allowed_exts:
                continue
            try:
                st = p.stat()
                out.append(
                    MediaItem(
                        path=p,
                        name=p.name,
                        category=cat,
                        category_label=CATEGORY_LABELS.get(cat, cat),
                        is_video=ext in VIDEO_EXTENSIONS,
                        is_audio=ext in AUDIO_EXTENSIONS,
                        size_bytes=st.st_size,
                        mtime=st.st_mtime,
                    )
                )
            except OSError:
                continue
        return out

    def list_videos_for_mp3(self, limit: int = 16) -> list[MediaItem]:
        """Return recent video files from YouTube folder + session so MP3 tab can add them in 1 click."""
        merged: list[MediaItem] = []
        seen: set[str] = set()

        # 1. Session-downloaded YouTube videos first
        for item in self._session_items_for({"yt"}, VIDEO_EXTENSIONS):
            k = _norm_key(item.path)
            if k not in seen:
                seen.add(k)
                merged.append(item)

        # 2. Active YouTube output directory (+ workspace YouTube dir if different)
        dirs_to_scan = [self.settings.get_youtube_dir()]
        ws_yt = self.settings.get_workspace_subdir("yt")
        if ws_yt.lower() != dirs_to_scan[0].lower():
            dirs_to_scan.append(ws_yt)

        for folder in dirs_to_scan:
            for item in _scan_dir_items(folder, "yt", VIDEO_EXTENSIONS, limit=limit * 2):
                k = _norm_key(item.path)
                if k not in seen:
                    seen.add(k)
                    merged.append(item)

        merged.sort(key=lambda x: x.mtime, reverse=True)
        return merged[:limit]

    def list_media_for_trim(self, category_filter: str = "all", limit: int = 20) -> list[MediaItem]:
        """Return recent audio/video files across YouTube, MP3, and Clips for instant loading in Trimmer."""
        allowed_cats = {"yt", "mp3", "trim"} if category_filter == "all" else {category_filter}
        merged: list[MediaItem] = []
        seen: set[str] = set()

        # 1. Session items first
        for item in self._session_items_for(allowed_cats, MEDIA_EXTENSIONS):
            k = _norm_key(item.path)
            if k not in seen:
                seen.add(k)
                merged.append(item)

        # 2. Configured + workspace directories per category
        cat_specs: list[tuple[str, list[str], set[str]]] = []
        if "yt" in allowed_cats:
            yt_dirs = [self.settings.get_youtube_dir()]
            ws_yt = self.settings.get_workspace_subdir("yt")
            if ws_yt.lower() != yt_dirs[0].lower():
                yt_dirs.append(ws_yt)
            cat_specs.append(("yt", yt_dirs, MEDIA_EXTENSIONS))

        if "mp3" in allowed_cats:
            mp3_dirs = [self.settings.get_mp3_dir()]
            ws_mp3 = self.settings.get_workspace_subdir("mp3")
            if ws_mp3.lower() != mp3_dirs[0].lower():
                mp3_dirs.append(ws_mp3)
            cat_specs.append(("mp3", mp3_dirs, AUDIO_EXTENSIONS))

        if "trim" in allowed_cats:
            trim_dirs = [self.settings.get_trim_dir()]
            ws_trim = self.settings.get_workspace_subdir("trim")
            if ws_trim.lower() != trim_dirs[0].lower():
                trim_dirs.append(ws_trim)
            cat_specs.append(("trim", trim_dirs, AUDIO_EXTENSIONS))

        for cat, dirs, exts in cat_specs:
            for folder in dirs:
                for item in _scan_dir_items(folder, cat, exts, limit=limit):
                    k = _norm_key(item.path)
                    if k not in seen:
                        seen.add(k)
                        merged.append(item)

        merged.sort(key=lambda x: x.mtime, reverse=True)
        return merged[:limit]

    def get_counts(self) -> dict[str, int]:
        """Fast file counts across the 4 primary tool directories for Overview cards."""
        return {
            "shots": len(_scan_dir_items(self.settings.get_shots_dir(), "shots", IMAGE_EXTENSIONS, limit=999)),
            "yt": len(_scan_dir_items(self.settings.get_youtube_dir(), "yt", MEDIA_EXTENSIONS, limit=999)),
            "mp3": len(_scan_dir_items(self.settings.get_mp3_dir(), "mp3", AUDIO_EXTENSIONS, limit=999)),
            "trim": len(_scan_dir_items(self.settings.get_trim_dir(), "trim", AUDIO_EXTENSIONS, limit=999)),
        }
