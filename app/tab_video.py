"""Video Studio tab: Fast Screen Area Recording (MP4/GIF) + Video Compression & Trimming."""

from __future__ import annotations

import os
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QRect, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCursor, QDragEnterEvent, QDropEvent, QGuiApplication, QScreen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import (
    VIDEO_EXTENSIONS,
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
from .icons import SkeuoIconLabel, bind_icon
from .tool_controls import CaptureBar, FileLabel, SourcePicker, icon_action
from .media_library import MediaItem, MediaLibraryService, format_file_size
from .screen_recorder import (
    FloatingRecorderBar,
    MultiScreenRecordSelector,
    RecordingBorderOverlay,
    ScreenRecordWorker,
    compute_even_capture_rect,
)
from .styles import (
    TechnicalLogSection,
    get_theme,
    make_card,
    make_divider,
)
from .toast import show_toast
from .wasapi_capture import get_microphone_label
from .workers import parse_ffmpeg_time_to_seconds, sanitize_filename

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
    if not ffprobe_path or not safe_is_file(ffprobe_path):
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
    finished_work = Signal(bool, str, str, object, object)  # ok, message, out_path, src_bytes, out_bytes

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
        output_name: str = "",
    ) -> None:
        super().__init__(parent)
        self.src_path = Path(src_path)
        self.out_dir = Path(out_dir)
        self.preset = preset
        self.start_sec = start_sec
        self.end_sec = end_sec
        self.remove_audio = remove_audio
        self.output_name = output_name
        self.src_duration = max(0.0, src_duration)

        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None

    @property
    def cancelled(self) -> bool:
        return self._cancel_event.is_set()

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

        if not safe_is_file(self.src_path):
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
        default_name = self.src_path.stem + suffix_map.get(self.preset, "_out")
        name = self.output_name.strip()
        if name.lower().endswith(ext):
            name = name[:-len(ext)]
        stem = sanitize_filename(name, fallback=default_name) if name else default_name
        out_path = make_unique_path(self.out_dir / f"{stem}{ext}")

        cmd: list[str] = [str(ffmpeg_path), "-y", "-hide_banner", "-loglevel", "error"]
        if start > 0:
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
            # Apply scaling and chroma alignment in one chain: FFmpeg only uses the last -vf.
            filters = []
            if self.preset in ("compact720", "tg20"):
                filters.append("scale=-2:'min(720,ih)'")
            filters.append("pad=ceil(iw/2)*2:ceil(ih/2)*2")
            cmd += ["-vf", ",".join(filters), "-c:v", "libx264", "-preset", "medium"]
            if self.preset == "tg20":
                # Target 19 MB, allowing some headroom for the container.
                audio_kbps = 0 if self.remove_audio else 96
                total_kbps = int((19.0 * 8192.0) / max(1.0, clip_dur))
                video_kbps = max(250, min(4200, total_kbps - audio_kbps))
                cmd += [
                    "-b:v", f"{video_kbps}k",
                    "-maxrate", f"{int(video_kbps * 1.25)}k",
                    "-bufsize", f"{int(video_kbps * 2)}k",
                ]
            else:
                crf = {"compact720": 26, "hq": 20}.get(self.preset, 24)
                cmd += ["-crf", str(crf)]
            cmd += ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]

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
                already_cancelled = self._cancel_event.is_set()
            if already_cancelled:
                kill_process_tree(proc)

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

        if ret != 0 or not safe_is_file(out_path) or out_path.stat().st_size == 0:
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
            if safe_is_file(p):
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

        self.sub_lbl = QLabel("MP4, MKV, MOV, AVI, WebM")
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
            if safe_is_file(p) and p.suffix.lower() in VIDEO_EXTENSIONS:
                self.file_dropped.emit(str(p))
                event.acceptProposedAction()
                return


class VideoStudioTab(QWidget):
    """Manage the independent recording and compression pages and their workers."""

    compress_requested = Signal(str)
    trim_video_requested = Signal(str)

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

        # Video compress/trim state
        self._src_video_path: str = ""
        self._src_video_info: dict = {}
        self._probe_worker: Optional[_VideoProbeWorker] = None
        self._compress_worker: Optional[VideoCompressWorker] = None
        self._last_output_path: str = ""
        self._studio_videos: list[MediaItem] = []

        self._build_ui()
        self.sync_from_settings()
        if not defer_library:
            self.refresh_recordings_list()
            self.refresh_library_suggestions()

    def _build_ui(self) -> None:
        self.compression_page = QWidget()
        for host, panel in ((self, self._build_record_panel()),
                            (self.compression_page, self._build_compress_panel())):
            outer = QVBoxLayout(host)
            outer.setContentsMargins(0, 0, 0, 0)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            panel.layout().setContentsMargins(18, 16, 18, 18)
            scroll.setWidget(panel)
            outer.addWidget(scroll)

    def _build_record_panel(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(14)
        self.capture_bar = CaptureBar(
            lambda mode: self.trigger_record(mode, from_ui=True), self.open_recordings_folder,
            lambda: self.open_settings_requested.emit("video"), recording=True)
        lay.addWidget(self.capture_bar)
        self.rec_area_btn = self.capture_bar.area
        self.rec_full_btn = self.capture_bar.full
        self.top_rec_hk_pill = self.capture_bar.hotkey
        self.rec_open_dir_btn = self.capture_bar.folder
        self.rec_stop_btn = QPushButton("■ Остановить запись")
        self.rec_stop_btn.setObjectName("DangerButton")
        self.rec_stop_btn.clicked.connect(self.stop_active_recording)
        self.capture_bar.layout().insertWidget(0, self.rec_stop_btn)
        self.rec_stop_btn.hide()
        self.rec_status_banner = QLabel()
        self.rec_status_banner.setWordWrap(True)
        lay.addWidget(self.rec_status_banner)
        self.rec_status_banner.hide()

        # Recordings library
        lib_head = QHBoxLayout()
        lib_head.setSpacing(8)
        self.rec_lib_title = QLabel("Библиотека записей (0)")
        self.rec_lib_title.setObjectName("DropTitle")
        lib_head.addWidget(self.rec_lib_title)
        lib_head.addStretch()

        self.rec_refresh_btn = icon_action("Обновить", "refresh", self._reload_recordings)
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
        self.rec_tech_log.hide()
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
        self.source = SourcePicker(self.drop_zone)
        self.open_result_dir_btn, self.video_settings_btn = self.source.add_output_actions(
            self._open_video_out_folder, lambda: self.open_settings_requested.emit("video"))
        self.studio_lib_refresh_btn = self.source.make_refresh_button(
            self.media_library, self.refresh_library_suggestions, "Обновить библиотеку видео")
        self.source.content_layout.addWidget(self.studio_lib_refresh_btn, alignment=Qt.AlignmentFlag.AlignRight)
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
        self.source.content_layout.addWidget(self.studio_lib_scroll)
        lay.addWidget(self.source)
        opts_card = self.compression_options = make_card()
        oc = QVBoxLayout(opts_card)
        oc.setContentsMargins(16, 14, 16, 14)
        oc.setSpacing(11)

        info_row = QHBoxLayout()
        info_row.setSpacing(10)
        self.src_name_lbl = FileLabel()
        self.src_name_lbl.setObjectName("VideoTitle")
        info_row.addWidget(self.src_name_lbl, stretch=1)

        self.src_meta_pill = QLabel("—")
        self.src_meta_pill.setObjectName("TagNeutral")
        info_row.addWidget(self.src_meta_pill)

        self.pick_video_btn = QPushButton("Другой файл...")
        self.pick_video_btn.setObjectName("SmallButton")
        self.pick_video_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pick_video_btn.clicked.connect(self._choose_another_video)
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

        audio = QHBoxLayout()
        self.mute_cb = QCheckBox("Удалить звук")
        audio.addWidget(self.mute_cb)
        audio.addStretch()
        self.trim_video_btn = QPushButton("Нарезка видео")
        self.trim_video_btn.setObjectName("SmallButton")
        self.trim_video_btn.clicked.connect(lambda: self.trim_video_requested.emit(self._src_video_path))
        audio.addWidget(self.trim_video_btn)
        oc.addLayout(audio)
        lay.addWidget(opts_card)

        # 4. Progress & status card
        prog_card = self.comp_progress_card = make_card()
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
        prog_card.hide()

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

        lay.addLayout(act)

        self.comp_tech_log = TechnicalLogSection()
        lay.addWidget(self.comp_tech_log)
        self.comp_tech_log.hide()
        lay.addStretch(1)

        self._on_preset_changed()
        self._update_compress_controls()
        return page

    # ------------------------------------------------------------------
    # Navigation & Settings Sync
    # ------------------------------------------------------------------
    def sync_from_settings(self) -> None:
        hk = get_hotkey_label(self.settings.rec_hotkey)
        self.top_rec_hk_pill.setText(hk)
        self.top_rec_hk_pill.setVisible(bool(hk))
        self.rec_open_dir_btn.setToolTip(self.settings.get_recordings_dir())
        self._update_compress_controls()

    def _on_hud_options_changed(self, fmt: str, rec_sys: bool, rec_mic: bool) -> None:
        self.settings.rec_format = fmt
        self.settings.rec_audio_system = rec_sys
        self.settings.rec_audio_mic = rec_mic
        save_settings(self.settings)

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

        self.rec_tech_log.show()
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
        self.capture_bar.group.setVisible(not busy)
        self.rec_stop_btn.setVisible(busy)

    def _set_rec_banner(self, text: str, kind: str = "normal") -> None:
        mapping = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.rec_status_banner.show()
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
    def _reload_recordings(self) -> None:
        if self.media_library:
            self.media_library.invalidate_cache()
        self.refresh_recordings_list()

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
            empty = QLabel("Записей пока нет")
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

            rl.addWidget(SkeuoIconLabel("gif" if item.path.suffix.lower() == ".gif" else "media_video", 30))

            info = QVBoxLayout()
            info.setSpacing(2)
            nm = FileLabel(item.name)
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
                if self.settings.is_module_enabled("video_trim"):
                    rl.addWidget(icon_action("Нарезка видео", "cut",
                                             lambda checked=False, p=str(item.path): self.trim_video_requested.emit(p)))
                if self.settings.is_module_enabled("compress"):
                    rl.addWidget(icon_action("Сжатие видео", "compress",
                                             lambda checked=False, p=str(item.path): self.compress_requested.emit(p)))
            rl.addWidget(icon_action("В папку", "open_folder",
                                     lambda checked=False, p=str(item.path): open_in_explorer(p, select_file=True)))
            self.rec_list_layout.addWidget(row)

    # ------------------------------------------------------------------
    # Video Compression & Trimming Logic
    # ------------------------------------------------------------------
    def refresh_library_suggestions(self) -> None:
        if self.media_library is None:
            self._studio_videos = []
        else:
            self._studio_videos = self.media_library.list_videos_for_studio(limit=18)

        self.studio_lib_scroll.setFixedHeight(min(156, max(44, len(self._studio_videos) * 50)))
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

            ic_name = "media_video" if item.category == "rec" else "youtube"
            rl.addWidget(SkeuoIconLabel(ic_name, 26))

            nm = FileLabel(item.name)
            nm.setObjectName("SectionTitle")
            nm.setToolTip(str(item.path))
            rl.addWidget(nm, stretch=1)

            cat_tag = QLabel(item.category_label)
            cat_tag.setObjectName("TagNeutral")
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

    def _choose_another_video(self):
        self._src_video_path = ""
        self._last_output_path = ""
        self.comp_progress_card.hide()
        self.comp_tech_log.hide()
        self._update_compress_controls()

    def load_video_for_compress(self, file_path: str) -> None:
        if self.is_compressing():
            return
        p = Path(file_path)
        if not safe_is_file(p):
            return
        self._src_video_path = str(p)
        self._src_video_info = {"duration": 0.0, "width": 0, "height": 0, "has_audio": True, "size_bytes": p.stat().st_size}
        self._last_output_path = ""
        self.src_name_lbl.set_name(p.name)
        self.src_name_lbl.setToolTip(str(p))
        self.src_meta_pill.setText(f"{format_file_size(p.stat().st_size)} · анализ…")
        self.comp_progress.setValue(0)
        self.comp_pct_lbl.setText("0%")
        self.comp_progress_card.hide()
        self.comp_tech_log.hide()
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
        parts.append(format_file_size(info["size_bytes"]))
        parts.append("Со звуком" if info["has_audio"] else "Без звука")
        self.src_meta_pill.setText(" · ".join(parts))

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
        src_p = Path(self._src_video_path)
        if self.settings.video_output_mode == "source":
            out_dir = str(src_p.parent)
        else:
            out_dir = self.settings.get_video_out_dir()

        preset = str(self.preset_combo.currentData() or "tg20")
        self.comp_tech_log.show()
        self.comp_tech_log.clear()
        self.comp_progress.setValue(0)
        self.comp_pct_lbl.setText("0%")
        self._set_comp_banner("Запуск обработки видео…", "normal")

        worker = VideoCompressWorker(
            src_path=self._src_video_path,
            out_dir=out_dir,
            preset=preset,
            start_sec=None,
            end_sec=None,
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
        self.comp_progress_card.show()
        self.comp_status_lbl.setText(text)
        self.comp_status_lbl.setObjectName(mapping.get(kind, "BannerNormal"))
        self.comp_status_lbl.style().unpolish(self.comp_status_lbl)
        self.comp_status_lbl.style().polish(self.comp_status_lbl)

    def _update_compress_controls(self) -> None:
        busy = self.is_compressing()
        has_file = bool(self._src_video_path)
        self.source.mode.setVisible(not has_file)
        self.source.drop_zone.setVisible(not has_file and self.source.mode.value() == "files")
        self.source.library.setVisible(not has_file and self.source.mode.value() == "library")
        self.compression_options.setVisible(has_file)
        self.compression_options.setEnabled(not busy)
        self.trim_video_btn.setVisible(self.settings.is_module_enabled("video_trim"))
        self.run_compress_btn.setVisible(has_file and not busy)
        self.cancel_compress_btn.setVisible(busy)
        self.open_result_file_btn.setVisible(not busy and safe_is_file(self._last_output_path))
        self.open_result_dir_btn.setToolTip(self._video_folder())
        self.open_result_dir_btn.setEnabled(bool(self._video_folder()))

    def _video_folder(self):
        if self.settings.video_output_mode == "source":
            return str(Path(self._src_video_path).parent) if self._src_video_path else ""
        return self.settings.get_video_out_dir()

    def _open_last_result_file(self) -> None:
        if self._last_output_path and safe_is_file(self._last_output_path):
            self._open_file_native(self._last_output_path)

    def _open_video_out_folder(self) -> None:
        if self._video_folder():
            ensure_and_open_dir(self._video_folder())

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
        return self._compress_worker is not None

    def is_busy(self) -> bool:
        return self.is_recording() or self.is_compressing()

    def cancel_work(self) -> None:
        self.cancel_active_recording()
        self.cancel_compress()

    def wait_for_stop(self) -> None:
        for worker in self.findChildren(_VideoProbeWorker):
            if worker.isRunning():
                worker.wait()
        if self._rec_worker is not None and self._rec_worker.isRunning():
            self._rec_worker.stop_recording()
            self._rec_worker.wait(4000)
        if self._compress_worker is not None and self._compress_worker.isRunning():
            self._compress_worker.cancel()
            self._compress_worker.wait(4000)
        self._teardown_rec_overlays()
