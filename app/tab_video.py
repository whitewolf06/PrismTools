"""Video Studio tab: Fast Screen Area Recording (MP4/GIF) + Video Compression & Trimming."""

from __future__ import annotations

import os
import re
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QRect, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCursor, QDragEnterEvent, QDropEvent, QGuiApplication, QScreen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .config import (
    VIDEO_EXTENSIONS,
    WORKSPACE_SUBDIRS,
    AppSettings,
    ensure_and_open_dir,
    find_ffmpeg,
    find_ffprobe,
    get_subprocess_flags,
    kill_process_tree,
    make_unique_path,
    open_file_default,
    open_in_explorer,
    safe_is_dir,
    safe_is_file,
    save_settings,
)
from .errors import translate_ffmpeg_error
from .hotkeys import get_hotkey_label
from .icons import SkeuoIconLabel, bind_icon, get_icon
from .media_library import MediaItem, MediaLibraryService, format_file_size
from .screen_recorder import (
    FloatingRecorderBar,
    MultiScreenRecordSelector,
    RecordingBorderOverlay,
    ScreenRecordWorker,
    compute_even_capture_rect,
)
from .styles import (
    CollapsibleSection,
    FlowLayout,
    SegmentedControl,
    TechnicalLogSection,
    get_theme,
    make_card,
    make_divider,
)
from .toast import show_toast
from .wasapi_capture import get_microphone_label, list_microphones
from .workers import parse_ffmpeg_time_to_seconds

VIDEO_PRESETS: list[tuple[str, str, str]] = [
    ("tg20", "Telegram < 20 МБ", "Подбирает битрейт автоматически под лимит 19 МБ (~720p)"),
    ("compact720", "Компактный 720p", "Уменьшает до 720p (CRF 26) — обычно в 3–5× меньше"),
    ("balanced", "Сбалансированный (CRF 24)", "Сохраняет разрешение, аккуратное сжатие H.264"),
    ("hq", "Высокое качество (CRF 20)", "Минимальные потери — идеально для обрезки"),
    ("gif", "GIF-анимация", "Оптимизированная палитра, 15 fps, ширина до 720px"),
]


def format_timecode(seconds: float) -> str:
    sec = max(0.0, float(seconds))
    hours = int(sec // 3600)
    rem = sec - hours * 3600
    mins = int(rem // 60)
    secs = rem - mins * 60
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:04.1f}"
    return f"{mins:02d}:{secs:04.1f}"


def parse_timecode(text: str) -> Optional[float]:
    """Parse SS, MM:SS, MM:SS.d, or HH:MM:SS.d into seconds."""
    raw = text.strip().replace(",", ".")
    if not raw:
        return None
    parts = raw.split(":")
    try:
        if len(parts) == 1:
            val = float(parts[0])
        elif len(parts) == 2:
            val = int(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 3:
            val = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        else:
            return None
        return max(0.0, val)
    except ValueError:
        return None


def probe_video_details(file_path: Path, ffprobe_path: Optional[Path]) -> dict:
    """Inspect duration, width, height, fps, has_audio, and file size via ffprobe."""
    info = {
        "duration": 0.0,
        "width": 0,
        "height": 0,
        "has_audio": False,
        "size_bytes": 0,
    }
    try:
        info["size_bytes"] = file_path.stat().st_size
    except OSError:
        pass
    if not ffprobe_path or not ffprobe_path.is_file():
        return info

    try:
        proc = subprocess.run(
            [
                str(ffprobe_path),
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,width,height",
                "-of",
                "default=noprint_wrappers=1",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=get_subprocess_flags(),
            timeout=15,
            check=False,
        )
        cur_type = ""
        for raw_line in proc.stdout.splitlines():
            line = raw_line.strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k == "duration" and v and v != "N/A":
                try:
                    info["duration"] = max(0.0, float(v))
                except ValueError:
                    pass
            elif k == "codec_type":
                cur_type = v.lower()
                if cur_type == "audio":
                    info["has_audio"] = True
            elif k == "width" and cur_type == "video" and v.isdigit():
                info["width"] = int(v)
            elif k == "height" and cur_type == "video" and v.isdigit():
                info["height"] = int(v)
    except Exception:
        pass
    return info


class _VideoProbeWorker(QThread):
    probed = Signal(str, dict)

    def __init__(self, file_path: str, parent=None) -> None:
        super().__init__(parent)
        self.file_path = file_path

    def run(self) -> None:
        info = probe_video_details(Path(self.file_path), find_ffprobe())
        self.probed.emit(self.file_path, info)


class VideoCompressWorker(QThread):
    """Compress, trim, mute, or convert a video file to MP4 / GIF via FFmpeg."""

    progress = Signal(int, str)  # percent (0..100), status_text
    log_line = Signal(str)
    finished_work = Signal(bool, str, str, int, int)  # ok, message, out_path, src_bytes, out_bytes

    def __init__(
        self,
        src_path: str,
        out_dir: str,
        preset: str,
        start_sec: Optional[float],
        end_sec: Optional[float],
        remove_audio: bool,
        src_duration: float,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.src_path = Path(src_path)
        self.out_dir = Path(out_dir)
        self.preset = preset
        self.start_sec = start_sec
        self.end_sec = end_sec
        self.remove_audio = remove_audio
        self.src_duration = max(0.0, src_duration)

        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            proc = self._proc
        if proc is not None:
            kill_process_tree(proc)

    def run(self) -> None:
        ffmpeg_path = find_ffmpeg()
        if not ffmpeg_path:
            self.finished_work.emit(False, "Не найден FFmpeg (bin/ffmpeg.exe).", "", 0, 0)
            return

        if not self.src_path.is_file():
            self.finished_work.emit(False, "Исходный видеофайл не найден.", "", 0, 0)
            return

        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.finished_work.emit(False, f"Не удалось создать папку: {exc}", "", 0, 0)
            return

        src_bytes = self.src_path.stat().st_size
        start = max(0.0, self.start_sec or 0.0)
        total_dur = self.src_duration
        if self.end_sec is not None and self.end_sec > start:
            clip_dur = self.end_sec - start
        elif total_dur > start:
            clip_dur = total_dur - start
        else:
            clip_dur = max(1.0, total_dur)

        suffix_map = {
            "tg20": "_tg",
            "compact720": "_720p",
            "balanced": "_comp",
            "hq": "_cut",
            "gif": "",
        }
        ext = ".gif" if self.preset == "gif" else ".mp4"
        out_path = make_unique_path(
            self.out_dir / f"{self.src_path.stem}{suffix_map.get(self.preset, '_out')}{ext}"
        )

        cmd: list[str] = [str(ffmpeg_path), "-y", "-hide_banner", "-loglevel", "error"]
        if start > 0.05:
            cmd += ["-ss", f"{start:.3f}"]
        cmd += ["-i", str(self.src_path)]
        if self.end_sec is not None and self.end_sec > start:
            cmd += ["-t", f"{clip_dur:.3f}"]

        if self.preset == "gif":
            vf = (
                "fps=15,scale='min(720,iw)':-1:flags=lanczos,"
                "split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];"
                "[s1][p]paletteuse=dither=bayer:bayer_scale=3"
            )
            cmd += ["-an", "-vf", vf]
        else:
            vf_parts: list[str] = []
            if self.preset in ("compact720", "tg20"):
                # Limit height to 720p without upscaling, keep even dimensions
                vf_parts.append("scale=-2:'min(720,ih)'")
            else:
                # Ensure even dimensions for yuv420p
                vf_parts.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
            cmd += ["-vf", ",".join(vf_parts)]

            if self.preset == "tg20":
                # Target <= 19.0 MB (leaving safe container margin under Telegram 20 MB)
                audio_kbps = 0 if self.remove_audio else 96
                total_kbps = int((19.0 * 8192.0) / max(1.0, clip_dur))
                video_kbps = max(250, min(4200, total_kbps - audio_kbps))
                cmd += [
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-b:v",
                    f"{video_kbps}k",
                    "-maxrate",
                    f"{int(video_kbps * 1.25)}k",
                    "-bufsize",
                    f"{int(video_kbps * 2)}k",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                ]
            elif self.preset == "compact720":
                cmd += [
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "26",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                ]
            elif self.preset == "hq":
                cmd += [
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "20",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                ]
            else:
                cmd += [
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "24",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                ]

            if self.remove_audio:
                cmd += ["-an"]
            else:
                cmd += ["-c:a", "aac", "-b:a", "96k" if self.preset == "tg20" else "128k"]

        cmd += ["-progress", "pipe:1", "-nostats", str(out_path)]
        self.log_line.emit(f"$ {' '.join(cmd)}")
        self.progress.emit(2, "Запуск обработки…")

        stderr_lines: list[str] = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=get_subprocess_flags(),
            )
            with self._lock:
                self._proc = proc

            def _drain_stderr() -> None:
                assert proc.stderr is not None
                for ln in proc.stderr:
                    s = ln.strip()
                    if s:
                        stderr_lines.append(s)
                        self.log_line.emit(s)

            t_err = threading.Thread(target=_drain_stderr, daemon=True)
            t_err.start()

            assert proc.stdout is not None
            for raw in proc.stdout:
                if self._cancel_event.is_set():
                    break
                line = raw.strip()
                if line.startswith("out_time="):
                    sec = parse_ffmpeg_time_to_seconds(line.split("=", 1)[1])
                    if sec is not None and clip_dur > 0:
                        pct = max(2, min(99, int((sec / clip_dur) * 100)))
                        self.progress.emit(pct, f"Обработка: {pct}%")
                elif line == "progress=end":
                    self.progress.emit(100, "Завершение…")

            proc.wait()
            t_err.join(timeout=1.5)
            ret = proc.returncode
        except Exception as exc:
            self._safe_unlink(out_path)
            self.finished_work.emit(False, f"Ошибка обработки видео: {exc}", "", src_bytes, 0)
            return
        finally:
            with self._lock:
                self._proc = None

        if self._cancel_event.is_set():
            self._safe_unlink(out_path)
            self.finished_work.emit(False, "Обработка отменена.", "", src_bytes, 0)
            return

        if ret != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
            self._safe_unlink(out_path)
            err = translate_ffmpeg_error("\n".join(stderr_lines))
            self.finished_work.emit(False, err or f"FFmpeg завершился с кодом {ret}.", "", src_bytes, 0)
            return

        out_bytes = out_path.stat().st_size
        self.progress.emit(100, "Готово")
        self.finished_work.emit(True, f"Сохранено: {out_path.name}", str(out_path), src_bytes, out_bytes)

    @staticmethod
    def _safe_unlink(p: Path) -> None:
        try:
            if p.is_file():
                p.unlink()
        except OSError:
            pass


class _VideoDropZone(QFrame):
    """Drag-and-drop / click area for picking a video file to compress or trim."""

    file_dropped = Signal(str)
    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(94)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(14)

        lay.addWidget(SkeuoIconLabel("video", 48))

        tv = QVBoxLayout()
        tv.setSpacing(3)
        self.title_lbl = QLabel("Перетащите видео сюда или нажмите для выбора")
        self.title_lbl.setObjectName("DropTitle")
        tv.addWidget(self.title_lbl)

        self.sub_lbl = QLabel("MP4, MKV, MOV, AVI, WebM · Обрезка по времени, сжатие под Telegram, удаление звука или GIF")
        self.sub_lbl.setObjectName("MutedLabel")
        self.sub_lbl.setWordWrap(True)
        tv.addWidget(self.sub_lbl)
        lay.addLayout(tv, stretch=1)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                p = Path(url.toLocalFile())
                if p.suffix.lower() in VIDEO_EXTENSIONS:
                    self.setProperty("dragActive", True)
                    self.style().unpolish(self)
                    self.style().polish(self)
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragLeaveEvent(self, _event) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        for url in event.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS:
                self.file_dropped.emit(str(p))
                event.acceptProposedAction()
                return


class VideoStudioTab(QWidget):
    """Unified 'Запись и видео' tab: Screen Area Recorder (MP4/GIF) + Video Compression & Trim."""

    open_settings_requested = Signal(str)
    hide_main_window_requested = Signal()
    restore_main_window_requested = Signal()
    media_created = Signal(str, str)  # category ("rec"), file_path
    activity_logged = Signal(str, str, str, str, object)  # icon, title, tool_label, meta, cb
    recording_state_changed = Signal(bool)  # True when actively recording

    def __init__(
        self,
        settings: AppSettings,
        media_library: Optional[MediaLibraryService] = None,
        parent: Optional[QWidget] = None,
        defer_library: bool = False,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.media_library = media_library

        # Recording state
        self._selector: Optional[MultiScreenRecordSelector] = None
        self._rec_worker: Optional[ScreenRecordWorker] = None
        self._rec_bar: Optional[FloatingRecorderBar] = None
        self._rec_border: Optional[RecordingBorderOverlay] = None
        self._pending_rec_target: Optional[tuple[QRect, QRect, QScreen]] = None
        self._hid_window_for_rec = False
        self._loading_settings = False

        # Video compress/trim state
        self._src_video_path: str = ""
        self._src_video_info: dict = {}
        self._probe_worker: Optional[_VideoProbeWorker] = None
        self._compress_worker: Optional[VideoCompressWorker] = None
        self._last_output_path: str = ""
        self._studio_videos: list[MediaItem] = []
        self._auto_expanded_lib = False

        self._build_ui()
        self.sync_from_settings()
        if not defer_library:
            self.refresh_recordings_list()
            self.refresh_library_suggestions()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(18, 16, 18, 18)
        root.setSpacing(14)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # Top mode switcher
        top_row = QHBoxLayout()
        top_row.setSpacing(10)
        self.mode_tabs = SegmentedControl(
            [
                ("record", "Запись экрана (MP4 / GIF)"),
                ("compress", "Сжатие и обрезка видео"),
            ]
        )
        self.mode_tabs.changed.connect(self._switch_mode)
        top_row.addWidget(self.mode_tabs)
        top_row.addStretch()

        self.top_rec_hk_pill = QLabel("")
        self.top_rec_hk_pill.setObjectName("KbdPill")
        top_row.addWidget(self.top_rec_hk_pill)
        root.addLayout(top_row)

        self.stack = QStackedWidget()
        self._page_record = self._build_record_panel()
        self._page_compress = self._build_compress_panel()
        self.stack.addWidget(self._page_record)
        self.stack.addWidget(self._page_compress)
        root.addWidget(self.stack, stretch=1)

    # ------------------------------------------------------------------
    # Sub-panel 1: Fast Screen Recording
    # ------------------------------------------------------------------
    def _build_record_panel(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        # 1. Recorder launch & quick options card
        hero_card = make_card()
        hc = QVBoxLayout(hero_card)
        hc.setContentsMargins(16, 15, 16, 15)
        hc.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(SkeuoIconLabel("record", 56))

        tv = QVBoxLayout()
        tv.setSpacing(3)
        t_lbl = QLabel("Быстрая запись области экрана")
        t_lbl.setObjectName("DropTitle")
        tv.addWidget(t_lbl)
        s_lbl = QLabel(
            "Выделите участок на любом мониторе, затем подтвердите формат и звук (ПК / микрофон) "
            "на компактной плавающей панели перед стартом. Готовые файлы сохраняются в \\Recordings."
        )
        s_lbl.setObjectName("MutedLabel")
        s_lbl.setWordWrap(True)
        tv.addWidget(s_lbl)
        top.addLayout(tv, stretch=1)
        hc.addLayout(top)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.rec_area_btn = QPushButton(" Записать область")
        self.rec_area_btn.setObjectName("PrimaryButton")
        bind_icon(self.rec_area_btn, "record", 20, variant="on_accent")
        self.rec_area_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rec_area_btn.clicked.connect(lambda: self.trigger_record("area", from_ui=True))
        btn_row.addWidget(self.rec_area_btn)

        self.rec_full_btn = QPushButton(" Весь экран")
        self.rec_full_btn.setObjectName("SoftButton")
        bind_icon(self.rec_full_btn, "screen", 24)
        self.rec_full_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rec_full_btn.clicked.connect(lambda: self.trigger_record("full", from_ui=True))
        btn_row.addWidget(self.rec_full_btn)

        self.rec_stop_btn = QPushButton("■ Остановить запись")
        self.rec_stop_btn.setObjectName("DangerButton")
        self.rec_stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rec_stop_btn.clicked.connect(self.stop_active_recording)
        self.rec_stop_btn.setVisible(False)
        btn_row.addWidget(self.rec_stop_btn)

        btn_row.addStretch()

        self.rec_open_dir_btn = QPushButton(" Папка")
        bind_icon(self.rec_open_dir_btn, "folder", 22)
        self.rec_open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rec_open_dir_btn.clicked.connect(self.open_recordings_folder)
        btn_row.addWidget(self.rec_open_dir_btn)

        self.rec_settings_btn = QPushButton(" Настройки")
        self.rec_settings_btn.setObjectName("GhostButton")
        bind_icon(self.rec_settings_btn, "settings", 22)
        self.rec_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rec_settings_btn.clicked.connect(lambda: self.open_settings_requested.emit("video"))
        btn_row.addWidget(self.rec_settings_btn)
        hc.addLayout(btn_row)

        hc.addWidget(make_divider())

        # Quick recording params row (wraps gracefully on narrow windows)
        opts = FlowLayout(h_spacing=10, v_spacing=8)

        fmt_grp = QWidget()
        fg = QHBoxLayout(fmt_grp)
        fg.setContentsMargins(0, 0, 0, 0)
        fg.setSpacing(8)
        fmt_lbl = QLabel("Формат:")
        fmt_lbl.setObjectName("SectionTitle")
        fg.addWidget(fmt_lbl)
        self.rec_fmt_seg = SegmentedControl([("mp4", "MP4"), ("gif", "GIF")])
        self.rec_fmt_seg.changed.connect(self._on_rec_options_changed)
        fg.addWidget(self.rec_fmt_seg)
        opts.addWidget(fmt_grp)

        fps_grp = QWidget()
        fpg = QHBoxLayout(fps_grp)
        fpg.setContentsMargins(0, 0, 0, 0)
        fpg.setSpacing(8)
        fps_lbl = QLabel("FPS:")
        fps_lbl.setObjectName("SectionTitle")
        fpg.addWidget(fps_lbl)
        self.rec_fps_combo = QComboBox()
        self.rec_fps_combo.setMinimumWidth(94)
        for fps in (15, 24, 30, 60):
            self.rec_fps_combo.addItem(f"{fps} fps", fps)
        self.rec_fps_combo.currentIndexChanged.connect(self._on_rec_options_changed)
        fpg.addWidget(self.rec_fps_combo)
        opts.addWidget(fps_grp)

        self.rec_mouse_cb = QCheckBox("Записывать курсор")
        self.rec_mouse_cb.toggled.connect(self._on_rec_options_changed)
        opts.addWidget(self.rec_mouse_cb)

        dir_grp = QWidget()
        dg = QHBoxLayout(dir_grp)
        dg.setContentsMargins(0, 0, 0, 0)
        dg.setSpacing(6)
        dg.addWidget(SkeuoIconLabel("folder", 24))
        self.rec_folder_pill = QLabel("")
        self.rec_folder_pill.setObjectName("TagNeutral")
        dg.addWidget(self.rec_folder_pill)
        opts.addWidget(dir_grp)
        hc.addLayout(opts)

        # Quick audio row (System Audio + Microphone + Mic selector, wraps gracefully)
        audio_row = FlowLayout(h_spacing=10, v_spacing=8)

        aud_lbl = QLabel("Звук (MP4):")
        aud_lbl.setObjectName("SectionTitle")
        audio_row.addWidget(aud_lbl)

        self.rec_sys_cb = QCheckBox("Звук экрана (ПК)")
        self.rec_sys_cb.setToolTip("Записывать системный звук Windows (WASAPI Loopback)")
        self.rec_sys_cb.toggled.connect(self._on_rec_options_changed)
        audio_row.addWidget(self.rec_sys_cb)

        self.rec_mic_cb = QCheckBox("Микрофон")
        self.rec_mic_cb.setToolTip("Записывать голос с выбранного микрофона")
        self.rec_mic_cb.toggled.connect(self._on_rec_options_changed)
        audio_row.addWidget(self.rec_mic_cb)

        self.rec_mic_combo = QComboBox()
        self.rec_mic_combo.setMinimumWidth(180)
        self.rec_mic_combo.setMaximumWidth(280)
        self.rec_mic_combo.setToolTip("Выберите микрофон (по умолчанию — системный Windows)")
        self.rec_mic_combo.currentIndexChanged.connect(self._on_rec_options_changed)
        audio_row.addWidget(self.rec_mic_combo)
        hc.addLayout(audio_row)

        self.rec_status_banner = QLabel(
            "Нажмите «Записать область» или горячую клавишу — после выделения появится панель "
            "с выбором звука и кнопкой «Начать» (автостарта нет)."
        )
        self.rec_status_banner.setObjectName("BannerNormal")
        self.rec_status_banner.setWordWrap(True)
        hc.addWidget(self.rec_status_banner)

        lay.addWidget(hero_card)

        # 2. Recordings library list
        lib_head = QHBoxLayout()
        lib_head.setSpacing(8)
        self.rec_lib_title = QLabel("Библиотека записей (0)")
        self.rec_lib_title.setObjectName("DropTitle")
        lib_head.addWidget(self.rec_lib_title)
        lib_head.addStretch()

        self.rec_refresh_btn = QPushButton(" Обновить")
        self.rec_refresh_btn.setObjectName("SmallButton")
        bind_icon(self.rec_refresh_btn, "refresh", 20)
        self.rec_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rec_refresh_btn.clicked.connect(self.refresh_recordings_list)
        lib_head.addWidget(self.rec_refresh_btn)
        lay.addLayout(lib_head)

        self.rec_list_card = make_card()
        rl_outer = QVBoxLayout(self.rec_list_card)
        rl_outer.setContentsMargins(12, 12, 12, 12)
        rl_outer.setSpacing(8)
        self.rec_list_layout = QVBoxLayout()
        self.rec_list_layout.setContentsMargins(0, 0, 0, 0)
        self.rec_list_layout.setSpacing(7)
        rl_outer.addLayout(self.rec_list_layout)
        lay.addWidget(self.rec_list_card)

        self.rec_tech_log = TechnicalLogSection()
        lay.addWidget(self.rec_tech_log)
        lay.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Sub-panel 2: Video Compression & Trimming
    # ------------------------------------------------------------------
    def _build_compress_panel(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # 1. Drop zone
        self.drop_zone = _VideoDropZone()
        self.drop_zone.clicked.connect(self._browse_video)
        self.drop_zone.file_dropped.connect(self.load_video_for_compress)
        lay.addWidget(self.drop_zone)

        # 2. Cross-tool library suggestions (Recordings + YouTube)
        self.lib_section = CollapsibleSection("Видео из Записей и YouTube (0)", expanded=False)
        lib_top = QHBoxLayout()
        lib_top.setSpacing(8)
        lib_hint = QLabel("Выберите ролик из записей экрана или загрузок YouTube в один клик:")
        lib_hint.setObjectName("MutedLabel")
        lib_top.addWidget(lib_hint, stretch=1)

        self.studio_lib_refresh_btn = QPushButton()
        self.studio_lib_refresh_btn.setObjectName("SmallButton")
        self.studio_lib_refresh_btn.setFixedSize(34, 30)
        bind_icon(self.studio_lib_refresh_btn, "refresh", 20)
        self.studio_lib_refresh_btn.setToolTip("Обновить библиотеку видео")
        self.studio_lib_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.studio_lib_refresh_btn.clicked.connect(self.refresh_library_suggestions)
        lib_top.addWidget(self.studio_lib_refresh_btn)
        self.lib_section.content_layout.addLayout(lib_top)

        self.studio_lib_scroll = QScrollArea()
        self.studio_lib_scroll.setWidgetResizable(True)
        self.studio_lib_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.studio_lib_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.studio_lib_scroll.setMaximumHeight(156)

        self.studio_lib_host = QWidget()
        self.studio_lib_host.setStyleSheet("background: transparent;")
        self.studio_lib_layout = QVBoxLayout(self.studio_lib_host)
        self.studio_lib_layout.setContentsMargins(0, 0, 0, 0)
        self.studio_lib_layout.setSpacing(6)
        self.studio_lib_scroll.setWidget(self.studio_lib_host)
        self.lib_section.content_layout.addWidget(self.studio_lib_scroll)
        lay.addWidget(self.lib_section)

        # 3. Selected video info + preset + trim card
        opts_card = make_card()
        oc = QVBoxLayout(opts_card)
        oc.setContentsMargins(16, 14, 16, 14)
        oc.setSpacing(11)

        info_row = QHBoxLayout()
        info_row.setSpacing(10)
        self.src_name_lbl = QLabel("Файл не выбран")
        self.src_name_lbl.setObjectName("VideoTitle")
        self.src_name_lbl.setWordWrap(True)
        info_row.addWidget(self.src_name_lbl, stretch=1)

        self.src_meta_pill = QLabel("—")
        self.src_meta_pill.setObjectName("TagNeutral")
        info_row.addWidget(self.src_meta_pill)

        self.pick_video_btn = QPushButton("Выбрать видео…")
        self.pick_video_btn.setObjectName("SmallButton")
        self.pick_video_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pick_video_btn.clicked.connect(self._browse_video)
        info_row.addWidget(self.pick_video_btn)
        oc.addLayout(info_row)

        oc.addWidget(make_divider())

        # Preset row
        preset_row = QHBoxLayout()
        preset_row.setSpacing(10)
        pr_lbl = QLabel("Пресет:")
        pr_lbl.setObjectName("SectionTitle")
        preset_row.addWidget(pr_lbl)

        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(230)
        for key, title, desc in VIDEO_PRESETS:
            self.preset_combo.addItem(title, key)
            self.preset_combo.setItemData(self.preset_combo.count() - 1, desc, Qt.ItemDataRole.ToolTipRole)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        preset_row.addWidget(self.preset_combo)

        self.preset_hint_lbl = QLabel("")
        self.preset_hint_lbl.setObjectName("MutedLabel")
        self.preset_hint_lbl.setWordWrap(True)
        preset_row.addWidget(self.preset_hint_lbl, stretch=1)
        oc.addLayout(preset_row)

        # Trim timecode + remove audio row
        trim_row = QHBoxLayout()
        trim_row.setSpacing(8)
        tr_lbl = QLabel("Обрезка:")
        tr_lbl.setObjectName("SectionTitle")
        trim_row.addWidget(tr_lbl)

        trim_row.addWidget(QLabel("От"))
        self.start_edit = QLineEdit("00:00.0")
        self.start_edit.setFixedWidth(90)
        self.start_edit.setPlaceholderText("00:00.0")
        trim_row.addWidget(self.start_edit)

        trim_row.addWidget(QLabel("До"))
        self.end_edit = QLineEdit("")
        self.end_edit.setFixedWidth(90)
        self.end_edit.setPlaceholderText("Конец")
        trim_row.addWidget(self.end_edit)

        reset_tc_btn = QPushButton("Сбросить")
        reset_tc_btn.setObjectName("SmallButton")
        reset_tc_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_tc_btn.clicked.connect(self._reset_timecodes)
        trim_row.addWidget(reset_tc_btn)

        trim_row.addSpacing(10)

        self.mute_cb = QCheckBox("Удалить звук")
        self.mute_cb.setToolTip("Сохранить видео без аудиодорожки (удобно для скринкастов)")
        trim_row.addWidget(self.mute_cb)

        trim_row.addStretch()
        oc.addLayout(trim_row)

        # Output folder strip
        out_strip = QHBoxLayout()
        out_strip.setSpacing(8)
        out_strip.addWidget(SkeuoIconLabel("folder", 24))
        self.video_folder_pill = QLabel("")
        self.video_folder_pill.setObjectName("TagNeutral")
        out_strip.addWidget(self.video_folder_pill)
        out_strip.addStretch()

        self.video_settings_btn = QPushButton(" Папка сохранения")
        self.video_settings_btn.setObjectName("GhostButton")
        bind_icon(self.video_settings_btn, "settings", 22)
        self.video_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.video_settings_btn.clicked.connect(lambda: self.open_settings_requested.emit("video"))
        out_strip.addWidget(self.video_settings_btn)
        oc.addLayout(out_strip)

        lay.addWidget(opts_card)

        # 4. Progress & status card
        prog_card = make_card()
        pc = QVBoxLayout(prog_card)
        pc.setContentsMargins(15, 11, 15, 12)
        pc.setSpacing(8)

        st_row = QHBoxLayout()
        st_row.setSpacing(10)
        self.comp_status_lbl = QLabel("Выберите видеофайл и пресет сжатия, затем нажмите «Сжать и сохранить».")
        self.comp_status_lbl.setObjectName("BannerNormal")
        self.comp_status_lbl.setWordWrap(True)
        st_row.addWidget(self.comp_status_lbl, stretch=1)

        self.comp_pct_lbl = QLabel("0%")
        self.comp_pct_lbl.setObjectName("PercentLabel")
        st_row.addWidget(self.comp_pct_lbl)
        pc.addLayout(st_row)

        self.comp_progress = QProgressBar()
        self.comp_progress.setRange(0, 100)
        self.comp_progress.setValue(0)
        self.comp_progress.setTextVisible(False)
        pc.addWidget(self.comp_progress)
        lay.addWidget(prog_card)

        # 5. Actions row
        act = QHBoxLayout()
        act.setSpacing(8)

        self.run_compress_btn = QPushButton(" Сжать и сохранить")
        self.run_compress_btn.setObjectName("PrimaryButton")
        bind_icon(self.run_compress_btn, "video", 20, variant="on_accent")
        self.run_compress_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_compress_btn.clicked.connect(self._start_compress)
        act.addWidget(self.run_compress_btn)

        self.cancel_compress_btn = QPushButton("Отмена")
        self.cancel_compress_btn.setObjectName("DangerButton")
        self.cancel_compress_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_compress_btn.clicked.connect(self.cancel_compress)
        act.addWidget(self.cancel_compress_btn)

        act.addStretch()

        self.open_result_file_btn = QPushButton("Открыть файл")
        self.open_result_file_btn.setObjectName("SoftButton")
        self.open_result_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_result_file_btn.clicked.connect(self._open_last_result_file)
        act.addWidget(self.open_result_file_btn)

        self.open_result_dir_btn = QPushButton(" Открыть папку")
        bind_icon(self.open_result_dir_btn, "folder", 22)
        self.open_result_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_result_dir_btn.clicked.connect(self._open_video_out_folder)
        act.addWidget(self.open_result_dir_btn)
        lay.addLayout(act)

        self.comp_tech_log = TechnicalLogSection()
        lay.addWidget(self.comp_tech_log)
        lay.addStretch(1)

        self._on_preset_changed()
        self._update_compress_controls()
        return page

    # ------------------------------------------------------------------
    # Navigation & Settings Sync
    # ------------------------------------------------------------------
    def open_subtool(self, key: str) -> None:
        if key in ("record", "compress"):
            self.mode_tabs.set_value(key, emit=False)
            self._switch_mode(key)

    def _switch_mode(self, key: str) -> None:
        self.stack.setCurrentWidget(self._page_record if key == "record" else self._page_compress)
        if key == "compress":
            self.refresh_library_suggestions()
        else:
            self.refresh_recordings_list()

    def sync_from_settings(self) -> None:
        self._loading_settings = True
        try:
            self.rec_fmt_seg.set_value(self.settings.rec_format, emit=False)
            idx = self.rec_fps_combo.findData(self.settings.rec_fps)
            if idx >= 0:
                self.rec_fps_combo.setCurrentIndex(idx)
            self.rec_mouse_cb.setChecked(self.settings.rec_draw_mouse)
            self.rec_sys_cb.setChecked(self.settings.rec_audio_system)
            self.rec_mic_cb.setChecked(self.settings.rec_audio_mic)
            self._populate_rec_mics(self.settings.rec_mic_device)
        finally:
            self._loading_settings = False
        self._sync_rec_audio_widgets()

        hk = get_hotkey_label(self.settings.rec_hotkey)
        if hk:
            self.top_rec_hk_pill.setText(f"Запись: {hk}")
            self.top_rec_hk_pill.setVisible(True)
        else:
            self.top_rec_hk_pill.setVisible(False)

        if self.settings.rec_use_custom_dir:
            raw = self.settings.get_recordings_dir()
            short = raw if len(raw) <= 34 else ("…" + raw[-33:])
            self.rec_folder_pill.setText(short)
            self.rec_folder_pill.setToolTip(raw)
        else:
            self.rec_folder_pill.setText(f"Общая (\\{WORKSPACE_SUBDIRS['rec']})")
            self.rec_folder_pill.setToolTip(self.settings.get_recordings_dir())

        vmode = self.settings.video_output_mode
        if vmode == "source":
            self.video_folder_pill.setText("Папка исходного видео")
            self.video_folder_pill.setToolTip("Сохраняется рядом с исходным видеофайлом")
        elif vmode == "workspace":
            self.video_folder_pill.setText(f"Общая (\\{WORKSPACE_SUBDIRS['rec']})")
            self.video_folder_pill.setToolTip(self.settings.get_video_out_dir())
        else:
            raw = self.settings.get_video_out_dir()
            short = raw if len(raw) <= 38 else ("…" + raw[-37:])
            self.video_folder_pill.setText(short)
            self.video_folder_pill.setToolTip(raw)

    def _populate_rec_mics(self, select_id: str) -> None:
        self.rec_mic_combo.clear()
        for dev_id, label in list_microphones():
            self.rec_mic_combo.addItem(label, dev_id)
        idx = self.rec_mic_combo.findData(select_id)
        if idx < 0:
            idx = 0
        if self.rec_mic_combo.count() > 0:
            self.rec_mic_combo.setCurrentIndex(idx)

    def _sync_rec_audio_widgets(self) -> None:
        is_mp4 = self.rec_fmt_seg.value() == "mp4"
        busy = self.is_recording()
        self.rec_sys_cb.setEnabled(is_mp4 and not busy)
        self.rec_mic_cb.setEnabled(is_mp4 and not busy)
        self.rec_mic_combo.setEnabled(is_mp4 and not busy)

    def _on_rec_options_changed(self, *_args) -> None:
        self._sync_rec_audio_widgets()
        if self._loading_settings:
            return
        self.settings.rec_format = self.rec_fmt_seg.value()
        self.settings.rec_fps = int(self.rec_fps_combo.currentData() or 30)
        self.settings.rec_draw_mouse = self.rec_mouse_cb.isChecked()
        self.settings.rec_audio_system = self.rec_sys_cb.isChecked()
        self.settings.rec_audio_mic = self.rec_mic_cb.isChecked()
        mic_data = self.rec_mic_combo.currentData()
        if mic_data:
            self.settings.rec_mic_device = str(mic_data)
        save_settings(self.settings)

    def _on_hud_options_changed(self, fmt: str, rec_sys: bool, rec_mic: bool) -> None:
        self.settings.rec_format = fmt
        self.settings.rec_audio_system = rec_sys
        self.settings.rec_audio_mic = rec_mic
        save_settings(self.settings)
        self._loading_settings = True
        try:
            self.rec_fmt_seg.set_value(fmt, emit=False)
            self.rec_sys_cb.setChecked(rec_sys)
            self.rec_mic_cb.setChecked(rec_mic)
        finally:
            self._loading_settings = False
        self._sync_rec_audio_widgets()

    # ------------------------------------------------------------------
    # Screen Recording Lifecycle (Select -> Armed Confirm -> Record)
    # ------------------------------------------------------------------
    def is_recording(self) -> bool:
        return self._rec_worker is not None and self._rec_worker.isRunning()

    def is_armed(self) -> bool:
        return self._rec_bar is not None and self._rec_bar.is_armed() and not self.is_recording()

    def trigger_record(self, mode: str = "area", from_ui: bool = False) -> None:
        """Select area -> show pre-start confirmation HUD; if armed -> start; if recording -> stop."""
        if self.is_recording():
            self.stop_active_recording()
            return
        if self.is_armed() and self._rec_bar is not None:
            self._rec_bar.trigger_start()
            return
        if self._selector is not None:
            return

        self._hid_window_for_rec = False
        delay_ms = 20
        if from_ui and self.settings.shot_hide_window:
            self._hid_window_for_rec = True
            self.hide_main_window_requested.emit()
            delay_ms = 220

        QTimer.singleShot(delay_ms, lambda m=mode: self._launch_record_capture(m))

    def _launch_record_capture(self, mode: str) -> None:
        if mode == "full":
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            if screen is None:
                self._restore_if_hid()
                return
            sg = screen.geometry()
            local_full = QRect(0, 0, sg.width(), sg.height())
            phys = compute_even_capture_rect(local_full, screen)
            self._arm_recording(phys, sg, screen)
            return

        sel = MultiScreenRecordSelector(
            fmt=self.settings.rec_format,
            fps=self.settings.rec_fps,
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
            parent=self,
        )
        sel.selected.connect(self._on_region_selected)
        sel.cancelled.connect(self._on_region_cancelled)
        self._selector = sel
        sel.start()

    def _on_region_selected(self, phys_rect: QRect, log_rect: QRect, screen: QScreen) -> None:
        self._selector = None
        self._arm_recording(phys_rect, log_rect, screen)

    def _on_region_cancelled(self) -> None:
        self._selector = None
        self._restore_if_hid()

    def _arm_recording(self, phys_rect: QRect, log_rect: QRect, screen: QScreen) -> None:
        """Show region border + confirmation HUD (format, system audio, mic, Start) without auto-starting."""
        self._teardown_rec_overlays()
        self._pending_rec_target = (phys_rect, log_rect, screen)

        t = get_theme(self.settings.ui_theme, self.settings.ui_accent)
        if log_rect != screen.geometry():
            border = RecordingBorderOverlay(log_rect, accent_hex=t["accent"])
            border.show()
            self._rec_border = border

        bar = FloatingRecorderBar(
            fmt=self.settings.rec_format,
            fps=self.settings.rec_fps,
            dims_text=f"{phys_rect.width()}×{phys_rect.height()}",
            rec_system=self.settings.rec_audio_system,
            rec_mic=self.settings.rec_audio_mic,
            mic_label=get_microphone_label(self.settings.rec_mic_device),
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
        )
        bar.options_changed.connect(self._on_hud_options_changed)
        bar.start_requested.connect(self._start_armed_recording)
        bar.stop_requested.connect(self.stop_active_recording)
        bar.cancel_requested.connect(self.cancel_active_recording)
        bar.position_near_rect(log_rect, screen)
        bar.show()
        bar.raise_()
        bar.activateWindow()
        self._rec_bar = bar

        self._set_rec_banner(
            f"Область {phys_rect.width()}×{phys_rect.height()} выбрана. Настройте звук на панели и нажмите «Начать».",
            "normal",
        )

    def _start_armed_recording(self, fmt: str, rec_sys: bool, rec_mic: bool) -> None:
        if self._pending_rec_target is None or self.is_recording():
            return
        phys_rect, _log_rect, _screen = self._pending_rec_target
        self._on_hud_options_changed(fmt, rec_sys, rec_mic)

        fps = min(15, self.settings.rec_fps) if fmt == "gif" else self.settings.rec_fps
        out_dir = self.settings.get_recordings_dir()

        self.rec_tech_log.clear()
        audio_info = []
        if fmt == "mp4" and rec_sys:
            audio_info.append("звук ПК")
        if fmt == "mp4" and rec_mic:
            audio_info.append("микрофон")
        aud_txt = f", {' + '.join(audio_info)}" if audio_info else ""
        self._set_rec_banner(
            f"Идёт запись {fmt.upper()} ({phys_rect.width()}×{phys_rect.height()}, {fps} fps{aud_txt})…",
            "normal",
        )

        if self._rec_border is not None:
            self._rec_border.set_recording(True)

        worker = ScreenRecordWorker(
            phys_rect=phys_rect,
            output_dir=out_dir,
            fmt=fmt,
            fps=fps,
            draw_mouse=self.settings.rec_draw_mouse,
            record_system_audio=rec_sys,
            record_mic=rec_mic,
            mic_device=self.settings.rec_mic_device,
            parent=self,
        )
        if self._rec_bar is not None:
            worker.recording_started.connect(self._rec_bar.start_clock)
        worker.status_changed.connect(self._on_rec_status_changed)
        worker.log_line.connect(self.rec_tech_log.append_line)
        worker.finished_recording.connect(self._on_recording_finished)
        worker.finished.connect(self._on_rec_thread_done)
        self._rec_worker = worker
        self._set_rec_ui_busy(True)
        self.recording_state_changed.emit(True)
        worker.start()

    def stop_active_recording(self) -> None:
        if self._rec_worker is not None and self._rec_worker.isRunning():
            if self._rec_border is not None:
                self._rec_border.hide()
            if self._rec_bar is not None:
                if self._rec_worker.fmt == "gif":
                    msg = "Сборка GIF…"
                elif self._rec_worker.record_system_audio or self._rec_worker.record_mic:
                    msg = "Сведение звука и видео…"
                else:
                    msg = "Сохранение MP4…"
                self._rec_bar.set_finalizing(msg)
            self._rec_worker.stop_recording()

    def cancel_active_recording(self) -> None:
        if self.is_recording() and self._rec_worker is not None:
            if self._rec_border is not None:
                self._rec_border.hide()
            if self._rec_bar is not None:
                self._rec_bar.set_finalizing("Отмена…")
            self._rec_worker.cancel_recording()
        elif self.is_armed():
            self._pending_rec_target = None
            self._teardown_rec_overlays()
            self._set_rec_banner("Запись отменена до старта.", "normal")
            self._restore_if_hid()

    def _on_rec_status_changed(self, text: str) -> None:
        if self._rec_bar is not None:
            self._rec_bar.set_finalizing(text)
        self._set_rec_banner(text, "normal")

    def _on_recording_finished(self, ok: bool, message: str, out_path: str, duration: float) -> None:
        self._teardown_rec_overlays()
        self._set_rec_ui_busy(False)
        self.recording_state_changed.emit(False)
        self._restore_if_hid()

        if ok and out_path:
            p = Path(out_path)
            size_txt = format_file_size(p.stat().st_size) if safe_is_file(p) else ""
            meta = f"{duration:.1f} с · {size_txt}" if size_txt else f"{duration:.1f} с"
            self._set_rec_banner(f"✓ {message} ({meta})", "success")
            self.media_created.emit("rec", out_path)
            self.activity_logged.emit(
                "record",
                p.name,
                "Запись экрана",
                meta,
                lambda fp=out_path: open_in_explorer(fp, select_file=True),
            )
            self.refresh_recordings_list()
            self.refresh_library_suggestions()
            show_toast(
                "Запись экрана сохранена",
                f"{p.name} ({meta})",
                kind="success",
                action_label="Открыть",
                on_action=lambda fp=out_path: open_file_default(fp),
            )
        else:
            is_cancel = "отменена" in message.lower()
            kind = "normal" if is_cancel else "error"
            self._set_rec_banner(message, kind)
            show_toast(
                "Запись отменена" if is_cancel else "Ошибка записи экрана",
                "" if is_cancel else message,
                kind="warning" if is_cancel else "error",
            )

    def _on_rec_thread_done(self) -> None:
        self._rec_worker = None

    def _teardown_rec_overlays(self) -> None:
        if self._rec_border is not None:
            self._rec_border.close()
            self._rec_border.deleteLater()
            self._rec_border = None
        if self._rec_bar is not None:
            self._rec_bar.close()
            self._rec_bar.deleteLater()
            self._rec_bar = None

    def _restore_if_hid(self) -> None:
        if self._hid_window_for_rec:
            self._hid_window_for_rec = False
            self.restore_main_window_requested.emit()

    def _set_rec_ui_busy(self, busy: bool) -> None:
        self.rec_area_btn.setEnabled(not busy)
        self.rec_full_btn.setEnabled(not busy)
        self.rec_fmt_seg.setEnabled(not busy)
        self.rec_fps_combo.setEnabled(not busy)
        self.rec_mouse_cb.setEnabled(not busy)
        self.rec_stop_btn.setVisible(busy)
        self._sync_rec_audio_widgets()

    def _set_rec_banner(self, text: str, kind: str = "normal") -> None:
        mapping = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.rec_status_banner.setText(text)
        self.rec_status_banner.setObjectName(mapping.get(kind, "BannerNormal"))
        self.rec_status_banner.style().unpolish(self.rec_status_banner)
        self.rec_status_banner.style().polish(self.rec_status_banner)

    def open_recordings_folder(self) -> None:
        folder = Path(self.settings.get_recordings_dir())
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        if safe_is_dir(folder):
            open_in_explorer(folder)

    # ------------------------------------------------------------------
    # Recordings Library List
    # ------------------------------------------------------------------
    def refresh_recordings_list(self) -> None:
        while self.rec_list_layout.count():
            child = self.rec_list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        items = self.media_library.list_recordings(limit=24) if self.media_library else []
        self.rec_lib_title.setText(f"Библиотека записей ({len(items)})")

        if not items:
            empty = QLabel(
                "Записей пока нет. Нажмите «Записать область» выше — готовые MP4 и GIF появятся здесь."
            )
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(10, 14, 10, 14)
            self.rec_list_layout.addWidget(empty)
            return

        for item in items:
            row = QFrame()
            row.setObjectName("InteractiveCard")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 8, 12, 8)
            rl.setSpacing(10)

            rl.addWidget(SkeuoIconLabel("record" if item.path.suffix.lower() != ".gif" else "video", 28))

            info = QVBoxLayout()
            info.setSpacing(2)
            nm = QLabel(item.name)
            nm.setObjectName("SectionTitle")
            nm.setToolTip(str(item.path))
            info.addWidget(nm)
            dt_txt = datetime.fromtimestamp(item.mtime).strftime("%d.%m.%Y %H:%M")
            sub = QLabel(f"{item.path.suffix.lstrip('.').upper()} · {format_file_size(item.size_bytes)} · {dt_txt}")
            sub.setObjectName("MutedLabel")
            info.addWidget(sub)
            rl.addLayout(info, stretch=1)

            open_btn = QPushButton("Открыть")
            open_btn.setObjectName("SmallButton")
            open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            open_btn.clicked.connect(lambda _c=False, p=str(item.path): self._open_file_native(p))
            rl.addWidget(open_btn)

            if item.is_video:
                comp_btn = QPushButton("Сжать / обрезать →")
                comp_btn.setObjectName("SoftSmallButton")
                comp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                comp_btn.clicked.connect(
                    lambda _c=False, p=str(item.path): self.load_video_for_compress(p, switch_tab=True)
                )
                rl.addWidget(comp_btn)

            exp_btn = QPushButton("В папку")
            exp_btn.setObjectName("SmallButton")
            exp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            exp_btn.clicked.connect(
                lambda _c=False, p=str(item.path): open_in_explorer(p, select_file=True)
            )
            rl.addWidget(exp_btn)
            self.rec_list_layout.addWidget(row)

    # ------------------------------------------------------------------
    # Video Compression & Trimming Logic
    # ------------------------------------------------------------------
    def refresh_library_suggestions(self) -> None:
        if self.media_library is None:
            self._studio_videos = []
        else:
            self._studio_videos = self.media_library.list_videos_for_studio(limit=18)

        n = len(self._studio_videos)
        self.lib_section._title = f"Видео из Записей и YouTube ({n})"
        self.lib_section.set_expanded(self.lib_section.is_expanded())
        if n > 0 and not self._src_video_path and not self._auto_expanded_lib:
            self._auto_expanded_lib = True
            self.lib_section.set_expanded(True)

        while self.studio_lib_layout.count():
            child = self.studio_lib_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not self._studio_videos:
            empty = QLabel(
                "Пока нет видео в папках «Записи» и «YouTube». Запишите экран или скачайте ролик — они появятся здесь."
            )
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            empty.setContentsMargins(6, 6, 6, 6)
            self.studio_lib_layout.addWidget(empty)
            self.studio_lib_scroll.setFixedHeight(44)
            return

        for item in self._studio_videos:
            card = QFrame()
            card.setObjectName("Card")
            rl = QHBoxLayout(card)
            rl.setContentsMargins(10, 6, 10, 6)
            rl.setSpacing(8)

            ic_name = "record" if item.category == "rec" else "youtube"
            rl.addWidget(SkeuoIconLabel(ic_name, 26))

            nm = QLabel(item.name)
            nm.setObjectName("SectionTitle")
            nm.setToolTip(str(item.path))
            rl.addWidget(nm, stretch=1)

            cat_tag = QLabel(item.category_label)
            cat_tag.setObjectName("TagOk" if item.category == "rec" else "TagNeutral")
            rl.addWidget(cat_tag)

            sz = QLabel(format_file_size(item.size_bytes))
            sz.setObjectName("MutedLabel")
            rl.addWidget(sz)

            pick_btn = QPushButton("Выбрать")
            pick_btn.setObjectName("SoftSmallButton")
            pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            pick_btn.clicked.connect(lambda _c=False, p=str(item.path): self.load_video_for_compress(p))
            rl.addWidget(pick_btn)
            self.studio_lib_layout.addWidget(card)

        self.studio_lib_scroll.setFixedHeight(min(156, max(54, len(self._studio_videos) * 48)))

    def _browse_video(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(VIDEO_EXTENSIONS))
        start_dir = self.settings.get_recordings_dir()
        if not safe_is_dir(start_dir):
            start_dir = self.settings.workspace_root
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите видеофайл",
            start_dir,
            f"Видеофайлы ({exts});;Все файлы (*.*)",
        )
        if chosen:
            self.load_video_for_compress(chosen)

    def load_video_for_compress(self, file_path: str, switch_tab: bool = False) -> None:
        if switch_tab:
            self.open_subtool("compress")
        p = Path(file_path)
        if not safe_is_file(p):
            return
        self._src_video_path = str(p)
        self._src_video_info = {"duration": 0.0, "width": 0, "height": 0, "has_audio": True, "size_bytes": p.stat().st_size}
        self.src_name_lbl.setText(p.name)
        self.src_name_lbl.setToolTip(str(p))
        self.src_meta_pill.setText(f"{format_file_size(p.stat().st_size)} · анализ…")
        self.start_edit.setText("00:00.0")
        self.end_edit.setText("")
        self.comp_progress.setValue(0)
        self.comp_pct_lbl.setText("0%")
        self._set_comp_banner("Видео загружено. Выберите пресет и нажмите «Сжать и сохранить».", "normal")
        self._update_compress_controls()

        self._probe_worker = _VideoProbeWorker(str(p), self)
        self._probe_worker.probed.connect(self._on_video_probed)
        self._probe_worker.start()

    def _on_video_probed(self, file_path: str, info: dict) -> None:
        if file_path != self._src_video_path:
            return
        self._src_video_info = info
        parts: list[str] = []
        if info["width"] and info["height"]:
            parts.append(f"{info['width']}×{info['height']}")
        if info["duration"] > 0:
            parts.append(format_timecode(info["duration"]))
            self.end_edit.setText(format_timecode(info["duration"]))
        parts.append(format_file_size(info["size_bytes"]))
        parts.append("Со звуком" if info["has_audio"] else "Без звука")
        self.src_meta_pill.setText(" · ".join(parts))

    def _reset_timecodes(self) -> None:
        self.start_edit.setText("00:00.0")
        dur = float(self._src_video_info.get("duration", 0.0))
        self.end_edit.setText(format_timecode(dur) if dur > 0 else "")

    def _on_preset_changed(self) -> None:
        key = str(self.preset_combo.currentData() or "tg20")
        for k, _title, desc in VIDEO_PRESETS:
            if k == key:
                self.preset_hint_lbl.setText(desc)
                break
        is_gif = key == "gif"
        self.mute_cb.setEnabled(not is_gif)
        if is_gif:
            self.mute_cb.setChecked(True)

    def _start_compress(self) -> None:
        if not self._src_video_path or self.is_compressing():
            return
        start_s = parse_timecode(self.start_edit.text())
        end_s = parse_timecode(self.end_edit.text())
        if self.start_edit.text().strip() and start_s is None:
            self._set_comp_banner("Неверный формат времени «От». Пример: 00:05.0 или 12", "error")
            return
        if self.end_edit.text().strip() and end_s is None:
            self._set_comp_banner("Неверный формат времени «До». Пример: 00:25.0 или 45", "error")
            return
        if start_s is not None and end_s is not None and end_s <= start_s:
            self._set_comp_banner("Время «До» должно быть больше времени «От».", "error")
            return

        src_p = Path(self._src_video_path)
        if self.settings.video_output_mode == "source":
            out_dir = str(src_p.parent)
        else:
            out_dir = self.settings.get_video_out_dir()

        preset = str(self.preset_combo.currentData() or "tg20")
        self.comp_tech_log.clear()
        self.comp_progress.setValue(0)
        self.comp_pct_lbl.setText("0%")
        self._set_comp_banner("Запуск обработки видео…", "normal")

        worker = VideoCompressWorker(
            src_path=self._src_video_path,
            out_dir=out_dir,
            preset=preset,
            start_sec=start_s,
            end_sec=end_s,
            remove_audio=self.mute_cb.isChecked(),
            src_duration=float(self._src_video_info.get("duration", 0.0)),
            parent=self,
        )
        worker.progress.connect(self._on_compress_progress)
        worker.log_line.connect(self.comp_tech_log.append_line)
        worker.finished_work.connect(self._on_compress_finished)
        worker.finished.connect(self._on_compress_thread_done)
        self._compress_worker = worker
        self._update_compress_controls()
        worker.start()

    def cancel_compress(self) -> None:
        if self._compress_worker is not None and self._compress_worker.isRunning():
            self._compress_worker.cancel()

    def _on_compress_progress(self, pct: int, status: str) -> None:
        self.comp_progress.setValue(pct)
        self.comp_pct_lbl.setText(f"{pct}%")
        self._set_comp_banner(status, "normal")

    def _on_compress_finished(
        self,
        ok: bool,
        message: str,
        out_path: str,
        src_bytes: int,
        out_bytes: int,
    ) -> None:
        if ok and out_path:
            self._last_output_path = out_path
            p = Path(out_path)
            if src_bytes > 0 and out_bytes > 0:
                diff_pct = int(round((1.0 - out_bytes / src_bytes) * 100))
                delta = f"−{diff_pct}%" if diff_pct >= 0 else f"+{abs(diff_pct)}%"
                summary = (
                    f"✓ Готово: {p.name}  ·  {format_file_size(src_bytes)} → "
                    f"{format_file_size(out_bytes)} ({delta})"
                )
            else:
                summary = f"✓ {message}"
            self._set_comp_banner(summary, "success")
            self.media_created.emit("rec", out_path)
            self.activity_logged.emit(
                "video",
                p.name,
                "Сжатие видео",
                f"{format_file_size(out_bytes)}",
                lambda fp=out_path: open_in_explorer(fp, select_file=True),
            )
            self.refresh_recordings_list()
            self.refresh_library_suggestions()
            show_toast(
                "Видео готово",
                summary.lstrip("✓ ").strip(),
                kind="success",
                action_label="Открыть",
                on_action=lambda fp=out_path: open_file_default(fp),
            )
        else:
            is_cancel = "отменена" in message.lower()
            kind = "normal" if is_cancel else "error"
            self._set_comp_banner(message, kind)
            show_toast(
                "Сжатие отменено" if is_cancel else "Ошибка обработки видео",
                "" if is_cancel else message,
                kind="warning" if is_cancel else "error",
            )

    def _on_compress_thread_done(self) -> None:
        self._compress_worker = None
        self._update_compress_controls()

    def _set_comp_banner(self, text: str, kind: str = "normal") -> None:
        mapping = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.comp_status_lbl.setText(text)
        self.comp_status_lbl.setObjectName(mapping.get(kind, "BannerNormal"))
        self.comp_status_lbl.style().unpolish(self.comp_status_lbl)
        self.comp_status_lbl.style().polish(self.comp_status_lbl)

    def _update_compress_controls(self) -> None:
        busy = self.is_compressing()
        has_file = bool(self._src_video_path)
        self.run_compress_btn.setEnabled(has_file and not busy)
        self.cancel_compress_btn.setEnabled(busy)
        self.pick_video_btn.setEnabled(not busy)
        self.preset_combo.setEnabled(not busy)
        self.start_edit.setEnabled(not busy)
        self.end_edit.setEnabled(not busy)
        self.open_result_file_btn.setEnabled(bool(self._last_output_path) and safe_is_file(self._last_output_path))

    def _open_last_result_file(self) -> None:
        if self._last_output_path and safe_is_file(self._last_output_path):
            self._open_file_native(self._last_output_path)

    def _open_video_out_folder(self) -> None:
        if self._last_output_path and safe_is_file(self._last_output_path):
            open_in_explorer(self._last_output_path, select_file=True)
            return
        ensure_and_open_dir(self.settings.get_video_out_dir())

    @staticmethod
    def _open_file_native(file_path: str) -> None:
        if safe_is_file(file_path):
            try:
                os.startfile(file_path)  # type: ignore[attr-defined]
            except OSError:
                open_in_explorer(file_path, select_file=True)

    # ------------------------------------------------------------------
    # Lifecycle & Theme
    # ------------------------------------------------------------------
    def is_compressing(self) -> bool:
        return self._compress_worker is not None and self._compress_worker.isRunning()

    def is_busy(self) -> bool:
        return self.is_recording() or self.is_compressing()

    def cancel_work(self) -> None:
        self.cancel_active_recording()
        self.cancel_compress()

    def wait_for_stop(self) -> None:
        if self._rec_worker is not None and self._rec_worker.isRunning():
            self._rec_worker.stop_recording()
            self._rec_worker.wait(4000)
        if self._compress_worker is not None and self._compress_worker.isRunning():
            self._compress_worker.cancel()
            self._compress_worker.wait(4000)
        self._teardown_rec_overlays()

    def apply_theme(self, theme_name: str, accent_name: str) -> None:
        self.rec_full_btn.setIcon(get_icon("screen", 24, theme_name, accent_name))
        self.rec_refresh_btn.setIcon(get_icon("refresh", 20, theme_name, accent_name))
        self.studio_lib_refresh_btn.setIcon(get_icon("refresh", 20, theme_name, accent_name))
