"""Cross-tool Media Library service syncing YouTube, MP3, Audio Clips, and Screenshots across WhiteKit."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from .config import (
    AUDIO_EXTENSIONS,
    IMAGE_EXTENSIONS as ALL_IMAGE_EXTENSIONS,
    MEDIA_EXTENSIONS,
    VIDEO_EXTENSIONS,
    AppSettings,
    safe_is_dir,
    safe_is_file,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
RECORDING_EXTENSIONS = VIDEO_EXTENSIONS | {".gif"}

CATEGORY_LABELS: dict[str, str] = {
    "yt": "Загрузчик",
    "rec": "Записи",
    "img": "Изображения",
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


def _norm_dir_key(folder_str: str) -> str:
    return os.path.normcase(os.path.normpath(folder_str or ""))


def _count_dir_files(folder_str: str, allowed_exts: set[str], limit: int = 999) -> int:
    """Fast file counter using os.scandir() with zero stat() or sorting overhead."""
    if not safe_is_dir(folder_str):
        return 0
    count = 0
    try:
        with os.scandir(folder_str) as it:
            for entry in it:
                try:
                    if not entry.is_file(follow_symlinks=True):
                        continue
                    _, ext = os.path.splitext(entry.name)
                    if ext.lower() in allowed_exts:
                        count += 1
                        if count >= limit:
                            break
                except OSError:
                    continue
    except OSError:
        return 0
    return count


def _scan_dir_items(
    folder_str: str,
    category: str,
    allowed_exts: set[str],
    limit: int = 40,
) -> list[MediaItem]:
    if not safe_is_dir(folder_str):
        return []
    found: list[tuple[float, int, str, str]] = []
    try:
        with os.scandir(folder_str) as it:
            for entry in it:
                try:
                    if not entry.is_file(follow_symlinks=True):
                        continue
                    name = entry.name
                    _, ext_raw = os.path.splitext(name)
                    ext = ext_raw.lower()
                    if ext not in allowed_exts:
                        continue
                    st = entry.stat(follow_symlinks=True)
                    found.append((st.st_mtime, st.st_size, entry.path, name))
                except OSError:
                    continue
    except OSError:
        return []

    found.sort(key=lambda t: t[0], reverse=True)
    label = CATEGORY_LABELS.get(category, category)
    items: list[MediaItem] = []
    for mtime, size_bytes, full_path, name in found[:limit]:
        _, ext_raw = os.path.splitext(name)
        ext = ext_raw.lower()
        items.append(
            MediaItem(
                path=Path(full_path),
                name=name,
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

    _CACHE_TTL_SEC = 2.5

    def __init__(self, settings: AppSettings, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        # Recent files created during this session (captures files saved outside workspace too!)
        self._session_files: list[tuple[str, Path]] = []
        # Short-TTL directory scan & count caches (invalidated immediately on register_file / notify_changed)
        self._scan_cache: dict[tuple[str, str, int], tuple[float, list[MediaItem]]] = {}
        self._count_cache: dict[tuple[str, str], tuple[float, int]] = {}

    def invalidate_cache(self) -> None:
        self._scan_cache.clear()
        self._count_cache.clear()

    def _cached_scan(
        self,
        folder_str: str,
        category: str,
        allowed_exts: set[str],
        limit: int = 40,
    ) -> list[MediaItem]:
        now = time.monotonic()
        key = (_norm_dir_key(folder_str), f"{category}:{len(allowed_exts)}", limit)
        hit = self._scan_cache.get(key)
        if hit is not None and (now - hit[0]) < self._CACHE_TTL_SEC:
            return hit[1]
        items = _scan_dir_items(folder_str, category, allowed_exts, limit=limit)
        self._scan_cache[key] = (now, items)
        return items

    def _cached_count(self, folder_str: str, category: str, allowed_exts: set[str]) -> int:
        now = time.monotonic()
        key = (_norm_dir_key(folder_str), f"{category}:{len(allowed_exts)}")
        hit = self._count_cache.get(key)
        if hit is not None and (now - hit[0]) < self._CACHE_TTL_SEC:
            return hit[1]
        cnt = _count_dir_files(folder_str, allowed_exts, limit=999)
        self._count_cache[key] = (now, cnt)
        return cnt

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
        self.invalidate_cache()
        self.library_changed.emit()

    def notify_changed(self) -> None:
        self.invalidate_cache()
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
        """Return recent video files from YouTube + Recordings + session so MP3 tab can add them in 1 click."""
        merged: list[MediaItem] = []
        seen: set[str] = set()

        # 1. Session-created YouTube & Recordings videos first
        for item in self._session_items_for({"yt", "rec"}, VIDEO_EXTENSIONS):
            k = _norm_key(item.path)
            if k not in seen:
                seen.add(k)
                merged.append(item)

        # 2. Active YouTube + Recordings directories
        cat_dirs: list[tuple[str, list[str]]] = []
        yt_dirs = [self.settings.get_youtube_dir()]
        ws_yt = self.settings.get_workspace_subdir("yt")
        if ws_yt.lower() != yt_dirs[0].lower():
            yt_dirs.append(ws_yt)
        cat_dirs.append(("yt", yt_dirs))

        rec_dirs = [self.settings.get_recordings_dir()]
        ws_rec = self.settings.get_workspace_subdir("rec")
        if ws_rec.lower() != rec_dirs[0].lower():
            rec_dirs.append(ws_rec)
        cat_dirs.append(("rec", rec_dirs))

        for cat, dirs in cat_dirs:
            for folder in dirs:
                for item in self._cached_scan(folder, cat, VIDEO_EXTENSIONS, limit=limit * 2):
                    k = _norm_key(item.path)
                    if k not in seen:
                        seen.add(k)
                        merged.append(item)

        merged.sort(key=lambda x: x.mtime, reverse=True)
        return merged[:limit]

    def list_recordings(self, limit: int = 30) -> list[MediaItem]:
        """Return recent screen recordings (MP4/GIF/video) from Recordings folder + session."""
        merged: list[MediaItem] = []
        seen: set[str] = set()
        for item in self._session_items_for({"rec"}, RECORDING_EXTENSIONS):
            k = _norm_key(item.path)
            if k not in seen:
                seen.add(k)
                merged.append(item)
        rec_dirs = [self.settings.get_recordings_dir()]
        ws_rec = self.settings.get_workspace_subdir("rec")
        if ws_rec.lower() != rec_dirs[0].lower():
            rec_dirs.append(ws_rec)
        for folder in rec_dirs:
            for item in self._cached_scan(folder, "rec", RECORDING_EXTENSIONS, limit=limit * 2):
                k = _norm_key(item.path)
                if k not in seen:
                    seen.add(k)
                    merged.append(item)
        merged.sort(key=lambda x: x.mtime, reverse=True)
        return merged[:limit]

    def list_videos_for_studio(self, limit: int = 20) -> list[MediaItem]:
        """Return recent videos from Recordings and YouTube for 1-click compression & trimming."""
        return self.list_videos_for_mp3(limit=limit)

    def list_images_for_converter(self, limit: int = 24) -> list[MediaItem]:
        """Return recent screenshots + saved images so Image Converter can pick them in 1 click."""
        merged: list[MediaItem] = []
        seen: set[str] = set()
        for item in self._session_items_for({"shots", "img"}, ALL_IMAGE_EXTENSIONS):
            k = _norm_key(item.path)
            if k not in seen:
                seen.add(k)
                merged.append(item)
        shot_dirs = [self.settings.get_shots_dir()]
        ws_shots = self.settings.get_workspace_subdir("shots")
        if ws_shots.lower() != shot_dirs[0].lower():
            shot_dirs.append(ws_shots)
        for folder in shot_dirs:
            for item in self._cached_scan(folder, "shots", ALL_IMAGE_EXTENSIONS, limit=limit * 2):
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
                for item in self._cached_scan(folder, cat, exts, limit=limit):
                    k = _norm_key(item.path)
                    if k not in seen:
                        seen.add(k)
                        merged.append(item)

        merged.sort(key=lambda x: x.mtime, reverse=True)
        return merged[:limit]

    def get_counts(self) -> dict[str, int]:
        """Fast file counts across primary tool directories for Overview cards (os.scandir + short TTL cache)."""
        return {
            "shots": self._cached_count(self.settings.get_shots_dir(), "shots", IMAGE_EXTENSIONS),
            "rec": self._cached_count(self.settings.get_recordings_dir(), "rec", RECORDING_EXTENSIONS),
            "img": self._cached_count(self.settings.get_images_dir(), "img", ALL_IMAGE_EXTENSIONS),
            "yt": self._cached_count(self.settings.get_youtube_dir(), "yt", MEDIA_EXTENSIONS),
            "mp3": self._cached_count(self.settings.get_mp3_dir(), "mp3", AUDIO_EXTENSIONS),
            "trim": self._cached_count(self.settings.get_trim_dir(), "trim", AUDIO_EXTENSIONS),
        }
