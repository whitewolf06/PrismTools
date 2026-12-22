"""Tab 3: Real-time audio playback, interactive waveform selection, and MP3 fragment trimming."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QFont,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QShortcut,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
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
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .config import (
    BITRATE_OPTIONS,
    MEDIA_EXTENSIONS,
    VIDEO_EXTENSIONS,
    AppSettings,
    open_file_default,
    open_in_explorer,
    ensure_and_open_dir,
    safe_is_file,
    save_settings,
)
from .i18n import tr
from .icons import SkeuoIconLabel, bind_icon
from .media_library import MediaItem, MediaLibraryService, format_file_size
from .styles import (
    FlowLayout,
    SegmentedControl,
    TechnicalLogSection,
    get_theme,
    load_legato_fonts,
    make_card,
    make_divider,
)
from .tool_controls import FileLabel, SourcePicker
from .tab_video import VideoCompressWorker
from .toast import show_toast
from .workers import (
    AudioTrimWorker,
    WaveformWorker,
    format_time_for_filename,
    format_time_ms,
    parse_time_to_ms,
)

MIN_CLIP_MS = 100


class VideoPreview(QWidget):
    """Draw on the same Qt surface as the scrolled controls, including when paused."""

    def __init__(self, player):
        super().__init__()
        self.setFixedHeight(186)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self._refresh)
        player.setVideoSink(self.sink)

    def _refresh(self, _frame):
        self.update()

    def paintEvent(self, event):
        frame = self.sink.videoFrame()
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
            if frame.isValid():
                options = QVideoFrame.PaintOptions()
                options.aspectRatioMode = Qt.AspectRatioMode.KeepAspectRatio
                frame.paint(painter, self.rect(), options)


class AudioTimelineWidget(QWidget):
    """Interactive waveform timeline with draggable Start/End handles and live playhead."""

    range_changed = Signal(int, int)  # start_ms, end_ms
    seek_requested = Signal(int)  # position_ms

    _RULER_HEIGHT = 22
    _SIDE_PAD = 12
    _HANDLE_HIT_PX = 12

    def __init__(
        self,
        theme_name: str = "dark",
        accent_name: str = "mint",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumHeight(112)
        self.setMaximumHeight(124)
        self.setMouseTracking(True)

        self._theme = get_theme(theme_name, accent_name)
        self._peaks: list[float] = []
        self._duration_ms: int = 0
        self._start_ms: int = 0
        self._end_ms: int = 0
        self._pos_ms: int = 0
        self._loading_waveform: bool = False
        self._drag_mode: Optional[str] = None  # "start" | "end" | "seek"

    def set_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        self._theme = get_theme(theme_name, accent_name)
        self.update()

    def set_loading(self, loading: bool) -> None:
        self._loading_waveform = loading
        self.update()

    def clear_media(self) -> None:
        self._peaks = []
        self._duration_ms = 0
        self._start_ms = 0
        self._end_ms = 0
        self._pos_ms = 0
        self._loading_waveform = False
        self._drag_mode = None
        self.update()

    def set_duration(self, duration_ms: int, reset_selection: bool = False) -> None:
        self._duration_ms = max(0, int(duration_ms))
        if reset_selection or self._end_ms <= 0 or self._end_ms > self._duration_ms:
            self._start_ms = 0
            self._end_ms = self._duration_ms
        if self._pos_ms > self._duration_ms:
            self._pos_ms = self._duration_ms
        self.update()

    def set_waveform(self, peaks: list[float]) -> None:
        self._peaks = list(peaks)
        self._loading_waveform = False
        self.update()

    def set_range(self, start_ms: int, end_ms: int) -> None:
        if self._duration_ms <= 0:
            self._start_ms = 0
            self._end_ms = 0
        else:
            s = max(0, min(int(start_ms), self._duration_ms))
            e = max(0, min(int(end_ms), self._duration_ms))
            if e < s:
                s, e = e, s
            self._start_ms = s
            self._end_ms = e
        self.update()

    def set_position(self, pos_ms: int) -> None:
        if self._duration_ms <= 0:
            self._pos_ms = 0
        else:
            self._pos_ms = max(0, min(int(pos_ms), self._duration_ms))
        self.update()

    def _track_rect(self) -> QRectF:
        return QRectF(
            self._SIDE_PAD,
            self._RULER_HEIGHT,
            max(10.0, self.width() - 2 * self._SIDE_PAD),
            max(20.0, self.height() - self._RULER_HEIGHT - 8),
        )

    def _ms_to_x(self, ms: int) -> float:
        rect = self._track_rect()
        if self._duration_ms <= 0:
            return rect.left()
        ratio = max(0.0, min(1.0, ms / self._duration_ms))
        return rect.left() + ratio * rect.width()

    def _x_to_ms(self, x: float) -> int:
        rect = self._track_rect()
        if self._duration_ms <= 0 or rect.width() <= 0:
            return 0
        ratio = max(0.0, min(1.0, (x - rect.left()) / rect.width()))
        return int(round(ratio * self._duration_ms))

    def _hit_test(self, x: float) -> Optional[str]:
        if self._duration_ms <= 0:
            return None
        sx = self._ms_to_x(self._start_ms)
        ex = self._ms_to_x(self._end_ms)
        dist_s = abs(x - sx)
        dist_e = abs(x - ex)
        if dist_s <= self._HANDLE_HIT_PX and dist_e <= self._HANDLE_HIT_PX:
            return "start" if dist_s <= dist_e else "end"
        if dist_s <= self._HANDLE_HIT_PX:
            return "start"
        if dist_e <= self._HANDLE_HIT_PX:
            return "end"
        return "seek"

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._duration_ms <= 0:
            super().mousePressEvent(event)
            return
        x = event.position().x()
        mode = self._hit_test(x)
        self._drag_mode = mode
        self._apply_drag(x)
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        x = event.position().x()
        if self._drag_mode is not None:
            self._apply_drag(x)
            event.accept()
            return
        hit = self._hit_test(x)
        if hit in ("start", "end"):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif hit == "seek":
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_mode is not None:
            self._drag_mode = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _apply_drag(self, x: float) -> None:
        ms = self._x_to_ms(x)
        min_gap = min(MIN_CLIP_MS, self._duration_ms)
        if self._drag_mode == "start":
            new_start = max(0, min(ms, max(0, self._end_ms - min_gap)))
            if new_start != self._start_ms:
                self._start_ms = new_start
                self.range_changed.emit(self._start_ms, self._end_ms)
                self.update()
        elif self._drag_mode == "end":
            new_end = min(self._duration_ms, max(ms, min(self._duration_ms, self._start_ms + min_gap)))
            if new_end != self._end_ms:
                self._end_ms = new_end
                self.range_changed.emit(self._start_ms, self._end_ms)
                self.update()
        elif self._drag_mode == "seek":
            self._pos_ms = ms
            self.seek_requested.emit(ms)
            self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = self._theme
        font_family = load_legato_fonts()

        # Outer container background
        outer = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setPen(QPen(QColor(t["border"]), 1.0))
        p.setBrush(QColor(t["wave_outer"]))
        p.drawRoundedRect(outer, 8.0, 8.0)

        rect = self._track_rect()

        if self._duration_ms <= 0:
            p.setPen(QColor(t["text_2"]))
            p.setFont(QFont(font_family, 9))
            p.drawText(
                outer,
                Qt.AlignmentFlag.AlignCenter,
                tr("Откройте или перетащите аудио- / видеофайл, чтобы увидеть звуковую волну и выбрать фрагмент"),
            )
            p.end()
            return

        # Ruler ticks & time labels
        self._draw_ruler(p, rect)

        # Inner waveform track box
        p.setPen(QPen(QColor(t["border"]), 1.0))
        p.setBrush(QColor(t["wave_bg"]))
        p.drawRoundedRect(rect, 6.0, 6.0)

        # Center baseline
        mid_y = rect.center().y()
        p.setPen(QPen(QColor(t["border"]), 1.0))
        p.drawLine(QPointF(rect.left() + 1, mid_y), QPointF(rect.right() - 1, mid_y))

        sx = self._ms_to_x(self._start_ms)
        ex = self._ms_to_x(self._end_ms)

        # Selection background highlight
        sel_rect = QRectF(sx, rect.top() + 1, max(1.0, ex - sx), rect.height() - 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(*t["wave_sel_fill"]))
        p.drawRect(sel_rect)

        # Dimmed outside regions
        p.setBrush(QColor(*t["wave_dim_fill"]))
        if sx > rect.left() + 1:
            p.drawRect(QRectF(rect.left() + 1, rect.top() + 1, sx - rect.left() - 1, rect.height() - 2))
        if ex < rect.right() - 1:
            p.drawRect(QRectF(ex, rect.top() + 1, rect.right() - ex - 1, rect.height() - 2))

        # Draw waveform bars
        if self._peaks:
            n = len(self._peaks)
            bar_step = rect.width() / n
            bar_w = max(1.2, bar_step * 0.72)
            max_half_h = (rect.height() - 14.0) / 2.0

            active_brush = QBrush(QColor(t["wave_active"]))
            muted_brush = QBrush(QColor(t["wave_muted"]))
            p.setPen(Qt.PenStyle.NoPen)

            for i, amp in enumerate(self._peaks):
                bx = rect.left() + (i + 0.5) * bar_step
                half_h = max(2.0, amp * max_half_h)
                p.setBrush(active_brush if sx <= bx <= ex else muted_brush)
                p.drawRoundedRect(
                    QRectF(bx - bar_w / 2.0, mid_y - half_h, bar_w, half_h * 2.0),
                    bar_w / 2.0,
                    bar_w / 2.0,
                )
        elif self._loading_waveform:
            p.setPen(QColor(t["text_2"]))
            p.setFont(QFont(font_family, 9))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, tr("Построение звуковой волны…"))

        # Selection top/bottom accent edges
        p.setPen(QPen(QColor(t["accent"]), 2.0))
        p.drawLine(QPointF(sx, rect.top() + 1), QPointF(ex, rect.top() + 1))
        p.drawLine(QPointF(sx, rect.bottom() - 1), QPointF(ex, rect.bottom() - 1))

        # Start & End draggable handles
        grip_color = QColor(t["on_accent"])
        self._draw_handle(p, sx, rect, QColor(t["wave_start"]), grip_color, is_start=True)
        self._draw_handle(p, ex, rect, QColor(t["wave_end"]), grip_color, is_start=False)

        # Live playhead line
        px = self._ms_to_x(self._pos_ms)
        playhead_col = QColor(t["wave_playhead"])
        p.setPen(QPen(playhead_col, 2.0))
        p.drawLine(QPointF(px, rect.top() - 2), QPointF(px, rect.bottom() + 2))

        head = QPainterPath()
        head.moveTo(px - 5.5, rect.top() - 7)
        head.lineTo(px + 5.5, rect.top() - 7)
        head.lineTo(px, rect.top() + 1)
        head.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(playhead_col)
        p.drawPath(head)

        p.end()

    def _draw_ruler(self, p: QPainter, rect: QRectF) -> None:
        total_sec = self._duration_ms / 1000.0
        if total_sec <= 0:
            return
        candidates = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600]
        target_ticks = max(4, int(rect.width() // 90))
        step = candidates[-1]
        for c in candidates:
            if total_sec / c <= target_ticks:
                step = c
                break

        font = QFont(load_legato_fonts(), 8)
        p.setFont(font)

        t = 0
        while t <= total_sec:
            x = self._ms_to_x(int(t * 1000))
            p.setPen(QPen(QColor(self._theme["border"]), 1.0))
            p.drawLine(QPointF(x, rect.top() - 4), QPointF(x, rect.top()))

            label = format_time_ms(int(t * 1000), include_tenths=False)
            p.setPen(QColor(self._theme["text_2"]))
            tx = max(rect.left(), min(x - 18, rect.right() - 42))
            p.drawText(QRectF(tx, 3, 46, 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
            t += step

    @staticmethod
    def _draw_handle(
        p: QPainter,
        x: float,
        rect: QRectF,
        color: QColor,
        grip_color: QColor,
        is_start: bool,
    ) -> None:
        p.setPen(QPen(color, 2.5))
        p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))

        tab_w = 10.0
        tab_h = 24.0
        tab_x = x - (tab_w if is_start else 0.0)
        tab_y = rect.center().y() - tab_h / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(tab_x, tab_y, tab_w, tab_h), 3.5, 3.5)

        p.setPen(QPen(grip_color, 1.3))
        gx = tab_x + tab_w / 2.0
        p.drawLine(QPointF(gx, tab_y + 6), QPointF(gx, tab_y + tab_h - 6))


class MediaTrimTab(QWidget):
    """Shared selection, playback and export controls for the two trimmers."""

    video = False

    open_settings_requested = Signal(str)  # "audio"
    media_created = Signal(str, str)  # category, file_path
    activity_logged = Signal(str, str, str, str, object)

    def __init__(
        self,
        settings: AppSettings,
        media_library: Optional[MediaLibraryService] = None,
        parent: QWidget | None = None,
        defer_library: bool = False,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.media_library = media_library
        self.setAcceptDrops(True)

        self._file_path: str = ""
        self._duration_ms: int = 0
        self._start_ms: int = 0
        self._end_ms: int = 0
        self._preview_clip_mode: bool = False
        self._custom_name_edited: bool = False
        self._loading_settings: bool = False
        self._last_saved_file: str = ""
        self._lib_filter: str = "all"
        self._lib_items: list[MediaItem] = []
        self._extensions = VIDEO_EXTENSIONS if self.video else MEDIA_EXTENSIONS
        self._has_audio = True

        self._waveform_worker: Optional[WaveformWorker] = None
        self._trim_worker: Optional[AudioTrimWorker | VideoCompressWorker] = None

        # Real-time audio playback engine (QtMultimedia)
        self._audio_output = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio_output)
        self._player.positionChanged.connect(self._on_player_position)
        self._player.durationChanged.connect(self._on_player_duration)
        self._player.playbackStateChanged.connect(self._on_playback_state_changed)
        self._player.errorOccurred.connect(self._on_player_error)

        # Smooth 30ms poll timer to enforce crisp stop-at-end during fragment preview
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(30)
        self._poll_timer.timeout.connect(self._on_poll_tick)

        self._build_ui()
        self.sync_from_settings()
        if not defer_library:
            self.refresh_library_suggestions()
        self._update_controls_state()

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
        root.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # 1. File selector / drop card
        self.file_card = QFrame()
        self.file_card.setObjectName("DropZone")
        self.file_card.setProperty("dragActive", False)
        fc_layout = QHBoxLayout(self.file_card)
        fc_layout.setContentsMargins(12, 8, 12, 8)
        fc_layout.setSpacing(10)

        file_info_v = QVBoxLayout()
        file_info_v.setSpacing(2)
        self.file_name_label = FileLabel(tr("Файл не выбран"))
        self.file_name_label.setObjectName("DropTitle")
        file_info_v.addWidget(self.file_name_label)

        self.file_hint_label = QLabel("Перетащите видео сюда" if self.video else "Перетащите аудио или видео сюда")
        self.file_hint_label.setObjectName("MutedLabel")
        self.file_hint_label.setWordWrap(True)
        file_info_v.addWidget(self.file_hint_label)
        fc_layout.addLayout(file_info_v, stretch=1)

        self.open_file_btn = QPushButton("Открыть файл...")
        self.open_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_file_btn.clicked.connect(self._choose_file)
        fc_layout.addWidget(self.open_file_btn)
        self.source = SourcePicker(self.file_card)
        self.open_folder_btn, self.settings_btn = self.source.add_output_actions(
            self._open_result_folder, lambda: self.open_settings_requested.emit("video" if self.video else "audio"))
        lib_bar = QHBoxLayout()
        lib_bar.setSpacing(8)
        filters = [("all", "Все"), ("yt", "YouTube"), ("rec", "Записи")]
        if not self.video:
            filters += [("mp3", "MP3"), ("trim", "Нарезка")]
        self.lib_filter_ctrl = SegmentedControl(filters)
        self.lib_filter_ctrl.changed.connect(self._on_lib_filter_changed)
        lib_bar.addWidget(self.lib_filter_ctrl)
        lib_bar.addStretch()

        self.lib_refresh_btn = self.source.make_refresh_button(
            self.media_library, self.refresh_library_suggestions, "Обновить список файлов из библиотеки PrismTools")
        lib_bar.addWidget(self.lib_refresh_btn)
        self.source.content_layout.addLayout(lib_bar)

        self.lib_scroll = QScrollArea()
        self.lib_scroll.setWidgetResizable(True)
        self.lib_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.lib_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lib_scroll.setMaximumHeight(148)

        self.lib_list_host = QWidget()
        self.lib_list_host.setStyleSheet("background: transparent;")
        self.lib_list_layout = QVBoxLayout(self.lib_list_host)
        self.lib_list_layout.setContentsMargins(0, 0, 0, 0)
        self.lib_list_layout.setSpacing(6)
        self.lib_scroll.setWidget(self.lib_list_host)
        self.source.content_layout.addWidget(self.lib_scroll)
        root.addWidget(self.source)

        # 2. Waveform + Playback + Markers card
        player_card = self.player_card = make_card()
        pc_layout = QVBoxLayout(player_card)
        pc_layout.setContentsMargins(12, 10, 12, 10)
        pc_layout.setSpacing(8)

        if self.video:
            self.video_preview = VideoPreview(self._player)
            pc_layout.addWidget(self.video_preview)
        self.timeline = AudioTimelineWidget(
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
        )
        if self.video:
            self.timeline.setFixedHeight(78)
        self.timeline.range_changed.connect(self._on_timeline_range_changed)
        self.timeline.seek_requested.connect(self._on_timeline_seek)
        pc_layout.addWidget(self.timeline)

        # Time readout row
        time_row = QHBoxLayout()
        time_row.setSpacing(10)
        self.current_time_label = QLabel("Текущее время: 00:00.0 / 00:00.0")
        self.current_time_label.setObjectName("MutedLabel")
        time_row.addWidget(self.current_time_label)
        time_row.addStretch()

        self.clip_duration_label = QLabel("Выбранный фрагмент: 00:00.0")
        self.clip_duration_label.setObjectName("SectionTitle")
        time_row.addWidget(self.clip_duration_label)
        pc_layout.addLayout(time_row)

        # Playback controls row (wraps cleanly on narrow windows)
        play_row = FlowLayout(h_spacing=8, v_spacing=8)

        self.play_btn = QPushButton("Воспроизвести")
        bind_icon(self.play_btn, "play", 17, variant="on_accent")
        self.play_btn.setObjectName("PrimaryButton")
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setMinimumWidth(148)
        self.play_btn.clicked.connect(self._toggle_play_pause)
        play_row.addWidget(self.play_btn)

        self.back5_btn = QPushButton("−5 с")
        self.back5_btn.setObjectName("SmallButton")
        self.back5_btn.setToolTip("Назад на 5 секунд")
        self.back5_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back5_btn.clicked.connect(lambda: self._skip_seconds(-5))
        play_row.addWidget(self.back5_btn)

        self.fwd5_btn = QPushButton("+5 с")
        self.fwd5_btn.setObjectName("SmallButton")
        self.fwd5_btn.setToolTip("Вперёд на 5 секунд")
        self.fwd5_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fwd5_btn.clicked.connect(lambda: self._skip_seconds(5))
        play_row.addWidget(self.fwd5_btn)

        self.preview_clip_btn = QPushButton("Смотреть фрагмент" if self.video else "Прослушать фрагмент")
        bind_icon(self.preview_clip_btn, "clip", 17, variant="action")
        self.preview_clip_btn.setObjectName("SoftButton")
        self.preview_clip_btn.setToolTip("Воспроизвести только выделенный участок от Начала до Конца")
        self.preview_clip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_clip_btn.clicked.connect(self._play_selected_fragment)
        play_row.addWidget(self.preview_clip_btn)

        vol_grp = QWidget()
        vg = QHBoxLayout(vol_grp)
        vg.setContentsMargins(0, 0, 0, 0)
        vg.setSpacing(6)
        vol_label = SkeuoIconLabel("volume", 18)
        vol_label.setToolTip("Громкость")
        vg.addWidget(vol_label)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setFixedWidth(92)
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        vg.addWidget(self.volume_slider)
        play_row.addWidget(vol_grp)
        pc_layout.addLayout(play_row)

        # Divider line
        pc_layout.addWidget(make_divider())

        # Start / End real-time marker controls (grouped so start/end stay intact when wrapping)
        markers_row = FlowLayout(h_spacing=10, v_spacing=8)

        start_grp = QWidget()
        sg = QHBoxLayout(start_grp)
        sg.setContentsMargins(0, 0, 0, 0)
        sg.setSpacing(6)
        self.mark_start_btn = QPushButton("Начало")
        self.mark_start_btn.setObjectName("SuccessButton")
        self.mark_start_btn.setToolTip("Поставить начало фрагмента на текущую позицию прослушивания")
        self.mark_start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mark_start_btn.clicked.connect(self._mark_start_here)
        sg.addWidget(self.mark_start_btn)

        self.start_edit = QLineEdit("00:00.0")
        self.start_edit.setFixedWidth(82)
        self.start_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.start_edit.setToolTip("Начало фрагмента (ММ:СС.д)")
        self.start_edit.editingFinished.connect(self._on_start_text_edited)
        sg.addWidget(self.start_edit)

        self.start_minus_btn = QPushButton("−")
        self.start_minus_btn.setObjectName("SmallButton")
        self.start_minus_btn.setFixedWidth(26)
        self.start_minus_btn.setToolTip("Сдвинуть начало на −0.5 сек")
        self.start_minus_btn.clicked.connect(lambda: self._nudge_start(-500))
        sg.addWidget(self.start_minus_btn)

        self.start_plus_btn = QPushButton("+")
        self.start_plus_btn.setObjectName("SmallButton")
        self.start_plus_btn.setFixedWidth(26)
        self.start_plus_btn.setToolTip("Сдвинуть начало на +0.5 сек")
        self.start_plus_btn.clicked.connect(lambda: self._nudge_start(500))
        sg.addWidget(self.start_plus_btn)
        markers_row.addWidget(start_grp)

        end_grp = QWidget()
        eg = QHBoxLayout(end_grp)
        eg.setContentsMargins(0, 0, 0, 0)
        eg.setSpacing(6)
        self.mark_end_btn = QPushButton("Конец")
        self.mark_end_btn.setObjectName("DangerButton")
        self.mark_end_btn.setToolTip("Поставить конец фрагмента на текущую позицию прослушивания")
        self.mark_end_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mark_end_btn.clicked.connect(self._mark_end_here)
        eg.addWidget(self.mark_end_btn)

        self.end_edit = QLineEdit("00:00.0")
        self.end_edit.setFixedWidth(82)
        self.end_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.end_edit.setToolTip("Конец фрагмента (ММ:СС.д)")
        self.end_edit.editingFinished.connect(self._on_end_text_edited)
        eg.addWidget(self.end_edit)

        self.end_minus_btn = QPushButton("−")
        self.end_minus_btn.setObjectName("SmallButton")
        self.end_minus_btn.setFixedWidth(26)
        self.end_minus_btn.setToolTip("Сдвинуть конец на −0.5 сек")
        self.end_minus_btn.clicked.connect(lambda: self._nudge_end(-500))
        eg.addWidget(self.end_minus_btn)

        self.end_plus_btn = QPushButton("+")
        self.end_plus_btn.setObjectName("SmallButton")
        self.end_plus_btn.setFixedWidth(26)
        self.end_plus_btn.setToolTip("Сдвинуть конец на +0.5 сек")
        self.end_plus_btn.clicked.connect(lambda: self._nudge_end(500))
        eg.addWidget(self.end_plus_btn)
        markers_row.addWidget(end_grp)
        for button in (self.start_minus_btn, self.start_plus_btn, self.end_minus_btn, self.end_plus_btn):
            button.setStyleSheet("padding: 0;")
            button.setCursor(Qt.CursorShape.PointingHandCursor)

        self.reset_range_btn = QPushButton("Сбросить")
        self.reset_range_btn.setObjectName("SmallButton")
        self.reset_range_btn.setToolTip("Выделить весь файл целиком")
        self.reset_range_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_range_btn.clicked.connect(self._reset_selection)
        markers_row.addWidget(self.reset_range_btn)

        pc_layout.addLayout(markers_row)

        root.addWidget(player_card)

        # 3. Compact export card (folder rule lives in Settings)
        export_card = self.export_card = make_card()
        ec_layout = QVBoxLayout(export_card)
        ec_layout.setContentsMargins(14, 12, 14, 12)
        ec_layout.setSpacing(10)

        name_br_row = QHBoxLayout()
        name_br_row.setSpacing(10)

        name_lbl = QLabel("Имя файла:")
        name_lbl.setObjectName("SectionTitle")
        name_br_row.addWidget(name_lbl)

        self.output_name_edit = QLineEdit()
        self.output_name_edit.setPlaceholderText("Заполнится автоматически по таймкоду")
        self.output_name_edit.textEdited.connect(self._on_output_name_edited)
        name_br_row.addWidget(self.output_name_edit, stretch=1)

        ext_lbl = QLabel(".mp4" if self.video else ".mp3")
        ext_lbl.setObjectName("MutedLabel")
        name_br_row.addWidget(ext_lbl)

        name_br_row.addSpacing(8)
        br_lbl = QLabel("Битрейт:")
        br_lbl.setObjectName("SectionTitle")
        name_br_row.addWidget(br_lbl)

        self.bitrate_combo = QComboBox()
        self.bitrate_combo.setMinimumWidth(145)
        for br in BITRATE_OPTIONS:
            self.bitrate_combo.addItem(f"{br} кбит/с", br)
        self.bitrate_combo.currentIndexChanged.connect(self._save_current_settings)
        name_br_row.addWidget(self.bitrate_combo)
        if self.video:
            br_lbl.hide()
            self.bitrate_combo.hide()
            self.mute_cb = QCheckBox("Удалить звук")
            name_br_row.addWidget(self.mute_cb)
        ec_layout.addLayout(name_br_row)

        root.addWidget(export_card)

        # 4. Status & Progress card
        prog_card = self.progress_card = make_card()
        pr_layout = QVBoxLayout(prog_card)
        pr_layout.setContentsMargins(12, 8, 12, 10)
        pr_layout.setSpacing(6)

        st_row = QHBoxLayout()
        st_row.setSpacing(10)
        self.status_label = QLabel("Откройте аудио- или видеофайл, выберите нужный участок и сохраните фрагмент.")
        self.status_label.setObjectName("BannerNormal")
        self.status_label.setWordWrap(True)
        st_row.addWidget(self.status_label, stretch=1)

        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("PercentLabel")
        st_row.addWidget(self.percent_label)
        pr_layout.addLayout(st_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        pr_layout.addWidget(self.progress_bar)
        root.addWidget(prog_card)
        prog_card.hide()

        # 5. Action buttons
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.save_clip_btn = QPushButton("Сохранить MP4" if self.video else "Сохранить MP3")
        bind_icon(self.save_clip_btn, "cut", 17, variant="on_accent")
        self.save_clip_btn.setObjectName("PrimaryButton")
        self.save_clip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_clip_btn.clicked.connect(self._start_trim)
        actions.addWidget(self.save_clip_btn)

        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_work)
        actions.addWidget(self.cancel_btn)

        actions.addStretch()

        root.addLayout(actions)

        # 6. Technical log
        self.tech_log = TechnicalLogSection()
        root.addWidget(self.tech_log)
        self.tech_log.hide()
        root.addStretch(1)

        # Convenient Spacebar play/pause shortcut scoped to this tab
        self._space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._space_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._space_shortcut.activated.connect(self._on_space_pressed)

    def sync_from_settings(self) -> None:
        self._loading_settings = True
        try:
            idx = self.bitrate_combo.findData(self.settings.trim_bitrate)
            if idx >= 0:
                self.bitrate_combo.setCurrentIndex(idx)
            self.volume_slider.setValue(self.settings.trim_volume)
            self._audio_output.setVolume(self.settings.trim_volume / 100.0)
        finally:
            self._loading_settings = False

        self._update_controls_state()

    def _output_dir(self):
        mode = self.settings.video_output_mode if self.video else self.settings.trim_output_mode
        if mode == "source":
            return str(Path(self._file_path).parent) if self._file_path else ""
        return self.settings.get_video_out_dir() if self.video else self.settings.get_trim_dir()

    # ---------- Cross-Tool Library Picker ----------
    def _on_lib_filter_changed(self, cat: str) -> None:
        self._lib_filter = cat
        self.refresh_library_suggestions()

    def refresh_library_suggestions(self) -> None:
        if self.media_library is None:
            self._lib_items = []
        elif self.video:
            self._lib_items = self.media_library.list_videos_for_studio(limit=24, category_filter=self._lib_filter)
        else:
            self._lib_items = self.media_library.list_media_for_trim(category_filter=self._lib_filter, limit=20)
        self._render_library_suggestions()

    def _render_library_suggestions(self) -> None:
        while self.lib_list_layout.count():
            child = self.lib_list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not self._lib_items:
            empty = QLabel("В этой категории пока нет файлов")
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            empty.setContentsMargins(6, 6, 6, 6)
            self.lib_list_layout.addWidget(empty)
            self.lib_scroll.setFixedHeight(44)
            return

        active_norm = ""
        if self._file_path:
            try:
                active_norm = str(Path(self._file_path).resolve()).lower()
            except OSError:
                active_norm = self._file_path.lower()

        busy = self.is_busy()
        for item in self._lib_items:
            row_card = QFrame()
            row_card.setObjectName("Card")
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(10, 6, 10, 6)
            rl.setSpacing(8)

            cat_icon_map = {"yt": "youtube", "mp3": "mp3", "trim": "trim", "rec": "media_video"}
            ic = SkeuoIconLabel(cat_icon_map.get(item.category, "mp3"), 26)
            rl.addWidget(ic)

            name_lbl = FileLabel(item.name)
            name_lbl.setObjectName("SectionTitle")
            name_lbl.setToolTip(str(item.path))
            rl.addWidget(name_lbl, stretch=1)

            cat_tag = QLabel(item.category_label)
            cat_tag.setObjectName("TagNeutral")
            rl.addWidget(cat_tag)

            sz_lbl = QLabel(format_file_size(item.size_bytes))
            sz_lbl.setObjectName("MutedLabel")
            rl.addWidget(sz_lbl)

            try:
                item_norm = str(item.path.resolve()).lower()
            except OSError:
                item_norm = str(item.path).lower()
            is_loaded = bool(active_norm and item_norm == active_norm)

            open_btn = QPushButton("Открыт" if is_loaded else "Открыть")
            open_btn.setObjectName("SmallButton" if is_loaded else "SoftSmallButton")
            open_btn.setEnabled(not is_loaded and not busy)
            open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            open_btn.clicked.connect(lambda _c=False, p=str(item.path): self.load_file(p))
            rl.addWidget(open_btn)

            self.lib_list_layout.addWidget(row_card)

        visible_rows = min(3, len(self._lib_items))
        self.lib_scroll.setFixedHeight(visible_rows * 46 + 8)

    def _save_current_settings(self) -> None:
        if self._loading_settings:
            return
        if not self.video:
            self.settings.trim_bitrate = int(self.bitrate_combo.currentData())
        self.settings.trim_volume = self.volume_slider.value()
        save_settings(self.settings)

    def _set_banner(self, text: str, kind: str = "normal") -> None:
        names = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.progress_card.setVisible(bool(text))
        self.status_label.setText(text)
        self.status_label.setObjectName(names.get(kind, "BannerNormal"))
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _set_drop_active(self, active: bool) -> None:
        if self.file_card.property("dragActive") != active:
            self.file_card.setProperty("dragActive", active)
            self.file_card.style().unpolish(self.file_card)
            self.file_card.style().polish(self.file_card)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if not self.is_busy() and event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._set_drop_active(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._set_drop_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_drop_active(False)
        if self.is_busy():
            event.ignore()
            return
        urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        for raw in urls:
            p = Path(raw)
            if safe_is_file(p) and p.suffix.lower() in self._extensions:
                self.load_file(str(p))
                event.acceptProposedAction()
                return
        self._set_banner(
            "Выберите видеофайл" if self.video else "Выберите поддерживаемый аудио- или видеофайл (MP3, WAV, M4A, OGG, FLAC, MP4, MKV и др.).",
            "warning",
        )
        event.ignore()

    def _choose_file(self) -> None:
        if self.is_busy():
            return
        ext_list = " ".join(f"*{ext}" for ext in sorted(self._extensions))
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите видеофайл" if self.video else "Выберите аудио- или видеофайл",
            "",
            f"{tr('Видео') if self.video else tr('Аудио и видео')} ({ext_list})",
        )
        if chosen:
            self.load_file(chosen)

    def load_file(self, file_path: str) -> None:
        """Load an audio or video file for real-time listening and fragment cutting."""
        p = Path(file_path)
        if self.is_busy():
            return
        if self.video and p.suffix.lower() not in VIDEO_EXTENSIONS:
            self._set_banner("Выберите видеофайл", "warning")
            return
        if not safe_is_file(p):
            self._set_banner("Файл не найден.", "error")
            return

        # Stop previous playback and waveform job cleanly
        self._preview_clip_mode = False
        self._poll_timer.stop()
        self._player.stop()
        self._player.setSource(QUrl())

        if self._waveform_worker is not None and self._waveform_worker.isRunning():
            self._waveform_worker.cancel()
            self._waveform_worker.wait(1500)
        self._waveform_worker = None

        self._file_path = str(p.resolve())
        self._duration_ms = 0
        self._start_ms = 0
        self._end_ms = 0
        self._custom_name_edited = False
        self._last_saved_file = ""

        self.source.mode.set_value("files", emit=True)
        self._has_audio = True
        self.file_name_label.set_name(p.name)
        self.file_name_label.setToolTip(str(p))
        self.file_hint_label.hide()
        self.tech_log.hide()
        self.open_file_btn.setText("Другой файл...")
        self.progress_bar.setValue(0)
        self.percent_label.setText("0%")
        self.timeline.clear_media()
        self.timeline.set_loading(True)
        self._set_banner("Загрузка файла и построение звуковой волны...", "normal")

        # Load into QMediaPlayer for instant playback
        self._player.setSource(QUrl.fromLocalFile(self._file_path))
        if self.video:
            # Decode the first frame without starting playback.
            self._player.pause()

        # Compute waveform & exact duration via FFmpeg in background
        self._waveform_worker = WaveformWorker(self._file_path, num_bars=720, parent=self)
        self._waveform_worker.waveform_ready.connect(self._on_waveform_ready)
        self._waveform_worker.start()

        self._render_library_suggestions()
        self._update_controls_state()

    def _on_waveform_ready(self, peaks: list, duration_ms: int, has_audio: bool, error_msg: str) -> None:
        if self.sender() is not self._waveform_worker:
            return
        self._has_audio = has_audio
        if not has_audio and not self.video:
            self.timeline.clear_media()
            self._set_banner(error_msg or "В выбранном файле нет аудиодорожки.", "error")
            self._update_controls_state()
            return

        if duration_ms > 0 and self._duration_ms <= 0:
            self._apply_duration(duration_ms)
        elif duration_ms > 0:
            # Prefer more accurate ffprobe duration if player hasn't settled yet
            if abs(duration_ms - self._duration_ms) > 1500:
                self._apply_duration(duration_ms)

        self.timeline.set_waveform(peaks)
        if not self.is_busy():
            self._set_banner("" if self.video and not has_audio else error_msg, "warning")
        self._update_controls_state()

    def _on_player_duration(self, duration_ms: int) -> None:
        if duration_ms > 0:
            self._apply_duration(duration_ms)

    def _apply_duration(self, duration_ms: int) -> None:
        had_duration = self._duration_ms > 0
        self._duration_ms = int(duration_ms)
        if not had_duration or self._end_ms <= 0 or self._end_ms > self._duration_ms:
            self._start_ms = 0
            self._end_ms = self._duration_ms
        self.timeline.set_duration(self._duration_ms, reset_selection=not had_duration)
        self.timeline.set_range(self._start_ms, self._end_ms)
        self._refresh_time_labels()
        self._refresh_default_output_name()
        self._update_controls_state()

    def _on_player_position(self, pos_ms: int) -> None:
        self.timeline.set_position(pos_ms)
        self._update_current_time_label(pos_ms)
        if self._preview_clip_mode and self._end_ms > 0 and pos_ms >= self._end_ms:
            self._preview_clip_mode = False
            self._player.pause()
            self._player.setPosition(self._end_ms)

    def _on_poll_tick(self) -> None:
        pos = self._player.position()
        self.timeline.set_position(pos)
        self._update_current_time_label(pos)
        if self._preview_clip_mode and self._end_ms > 0 and pos >= self._end_ms:
            self._preview_clip_mode = False
            self._player.pause()
            self._player.setPosition(self._end_ms)

    def _on_playback_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        is_playing = state == QMediaPlayer.PlaybackState.PlayingState
        if is_playing:
            bind_icon(self.play_btn, "pause", 17, variant="on_accent")
            self.play_btn.setText("Пауза")
            self._poll_timer.start()
        else:
            bind_icon(self.play_btn, "play", 17, variant="on_accent")
            self.play_btn.setText("Воспроизвести")
            self._poll_timer.stop()
            if state == QMediaPlayer.PlaybackState.StoppedState:
                self._preview_clip_mode = False

    def _on_player_error(self, _error, error_string: str) -> None:
        if not self._file_path:
            return
        self.tech_log.append_line(f"[Плеер] {error_string}")
        self._set_banner(
            "Не удалось воспроизвести этот файл встроенным плеером. "
            "Вы всё равно можете указать границы по времени и вырезать MP3 через FFmpeg.",
            "warning",
        )

    def _on_space_pressed(self) -> None:
        # Do not hijack Space while typing inside a QLineEdit
        if isinstance(self.focusWidget(), QLineEdit):
            return
        if self._file_path and self._duration_ms > 0 and not self.is_busy():
            self._toggle_play_pause()

    def _toggle_play_pause(self) -> None:
        if not self._file_path:
            return
        self._preview_clip_mode = False
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            if self._duration_ms > 0 and self._player.position() >= self._duration_ms - 50:
                self._player.setPosition(0)
            self._player.play()

    def _play_selected_fragment(self) -> None:
        if not self._file_path or self._end_ms <= self._start_ms:
            return
        self._preview_clip_mode = True
        self._player.setPosition(self._start_ms)
        self._player.play()

    def _skip_seconds(self, delta_sec: int) -> None:
        if self._duration_ms <= 0:
            return
        self._preview_clip_mode = False
        target = max(0, min(self._duration_ms, self._player.position() + delta_sec * 1000))
        self._player.setPosition(target)
        self.timeline.set_position(target)
        self._update_current_time_label(target)

    def _on_volume_changed(self, value: int) -> None:
        self._audio_output.setVolume(value / 100.0)
        self._save_current_settings()

    def _on_timeline_seek(self, pos_ms: int) -> None:
        self._preview_clip_mode = False
        self._player.setPosition(pos_ms)
        self._update_current_time_label(pos_ms)

    def _on_timeline_range_changed(self, start_ms: int, end_ms: int) -> None:
        if self.video and self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self._on_timeline_seek(start_ms if start_ms != self._start_ms else max(start_ms, end_ms - 1))
        self._start_ms = start_ms
        self._end_ms = end_ms
        self._refresh_time_labels()
        self._refresh_default_output_name()

    def _mark_start_here(self) -> None:
        if self._duration_ms <= 0:
            return
        pos = self._player.position()
        min_gap = min(MIN_CLIP_MS, self._duration_ms)
        new_start = max(0, min(pos, max(0, self._duration_ms - min_gap)))
        new_end = self._end_ms
        if new_end - new_start < min_gap:
            new_end = self._duration_ms
        self._set_selection(new_start, new_end)

    def _mark_end_here(self) -> None:
        if self._duration_ms <= 0:
            return
        pos = self._player.position()
        min_gap = min(MIN_CLIP_MS, self._duration_ms)
        new_end = min(self._duration_ms, max(pos, min_gap))
        new_start = self._start_ms
        if new_end - new_start < min_gap:
            new_start = 0
        self._set_selection(new_start, new_end)

    def _nudge_start(self, delta_ms: int) -> None:
        if self._duration_ms <= 0:
            return
        min_gap = min(MIN_CLIP_MS, self._duration_ms)
        new_start = max(0, min(self._start_ms + delta_ms, max(0, self._end_ms - min_gap)))
        self._set_selection(new_start, self._end_ms)

    def _nudge_end(self, delta_ms: int) -> None:
        if self._duration_ms <= 0:
            return
        min_gap = min(MIN_CLIP_MS, self._duration_ms)
        new_end = min(self._duration_ms, max(self._end_ms + delta_ms, min(self._duration_ms, self._start_ms + min_gap)))
        self._set_selection(self._start_ms, new_end)

    def _on_start_text_edited(self) -> None:
        parsed = parse_time_to_ms(self.start_edit.text())
        if parsed is None or self._duration_ms <= 0:
            self._refresh_time_labels()
            return
        min_gap = min(MIN_CLIP_MS, self._duration_ms)
        new_start = max(0, min(parsed, max(0, self._end_ms - min_gap)))
        self._set_selection(new_start, self._end_ms)

    def _on_end_text_edited(self) -> None:
        parsed = parse_time_to_ms(self.end_edit.text())
        if parsed is None or self._duration_ms <= 0:
            self._refresh_time_labels()
            return
        min_gap = min(MIN_CLIP_MS, self._duration_ms)
        new_end = min(self._duration_ms, max(parsed, min(self._duration_ms, self._start_ms + min_gap)))
        self._set_selection(self._start_ms, new_end)

    def _reset_selection(self) -> None:
        if self._duration_ms > 0:
            self._set_selection(0, self._duration_ms)

    def _set_selection(self, start_ms: int, end_ms: int) -> None:
        self.timeline.set_range(start_ms, end_ms)
        self._on_timeline_range_changed(start_ms, end_ms)

    def _update_current_time_label(self, pos_ms: int) -> None:
        self.current_time_label.setText(
            f"Текущее время: {format_time_ms(pos_ms)} / {format_time_ms(self._duration_ms)}"
        )

    def _refresh_time_labels(self) -> None:
        self.start_edit.setText(format_time_ms(self._start_ms))
        self.end_edit.setText(format_time_ms(self._end_ms))
        clip_ms = max(0, self._end_ms - self._start_ms)
        self.clip_duration_label.setText(f"Выбранный фрагмент: {format_time_ms(clip_ms)}")
        self._update_current_time_label(self._player.position())

    def _on_output_name_edited(self, text: str) -> None:
        self._custom_name_edited = bool(text.strip())

    def _refresh_default_output_name(self) -> None:
        if self._custom_name_edited or not self._file_path:
            return
        stem = Path(self._file_path).stem
        suggested = f"{stem}_{format_time_for_filename(self._start_ms)}_{format_time_for_filename(self._end_ms)}"
        self.output_name_edit.setText(suggested)

    def _start_trim(self) -> None:
        if not self.video and not self._has_audio:
            return
        if self.is_busy() or not self._file_path or self._duration_ms <= 0:
            return

        if self._end_ms - self._start_ms < MIN_CLIP_MS:
            self._set_banner("Выбранный фрагмент слишком короткий (меньше 0.1 с).", "warning")
            return

        out_dir = self._output_dir()
        if not out_dir:
            self._set_banner("Укажите папку сохранения в разделе «Настройки».", "warning")
            return
        try:
            Path(out_dir).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

        self._save_current_settings()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.tech_log.show()
        self.tech_log.clear()
        self._set_banner("Вырезаем и сохраняем фрагмент...", "normal")

        output_name = self.output_name_edit.text().strip()
        if self.video:
            self._trim_worker = VideoCompressWorker(
                src_path=self._file_path, out_dir=out_dir, preset="hq",
                start_sec=self._start_ms / 1000, end_sec=self._end_ms / 1000,
                remove_audio=self.mute_cb.isChecked(), src_duration=self._duration_ms / 1000,
                output_name=output_name, parent=self)
            self._trim_worker.progress.connect(self._on_trim_progress)
            self._trim_worker.finished_work.connect(self._on_video_finished)
        else:
            self._trim_worker = AudioTrimWorker(
                src_path=self._file_path, start_ms=self._start_ms, end_ms=self._end_ms,
                bitrate=int(self.bitrate_combo.currentData()), output_dir=out_dir,
                output_name=output_name, parent=self)
            self._trim_worker.progress_updated.connect(self._on_trim_progress)
            self._trim_worker.finished_trim.connect(self._on_trim_finished)
        self._trim_worker.log_line.connect(self.tech_log.append_line)
        self._trim_worker.finished.connect(self._on_trim_thread_done)

        self._update_controls_state()
        self._trim_worker.start()

    def apply_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        self.timeline.set_theme(theme_name, accent_name)

    def _on_trim_progress(self, percent: int, status_text: str) -> None:
        clamped = max(0, min(100, percent))
        self.progress_bar.setValue(clamped)
        self.percent_label.setText(f"{clamped}%")
        self._set_banner(status_text, "normal")

    def _on_video_finished(self, ok, message, path, _in_bytes, _out_bytes):
        self._on_trim_finished(ok, message, path, not ok and self._trim_worker.cancelled)

    def _on_trim_finished(self, success: bool, message: str, output_path: str, cancelled: bool) -> None:
        if cancelled:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self._set_banner(message, "warning")
            show_toast("Сохранение фрагмента отменено", kind="warning", duration_ms=2600)
        elif success:
            self._last_saved_file = output_path
            self.progress_bar.setValue(100)
            self.percent_label.setText("100%")
            self._set_banner(message, "success")
            if output_path:
                self.media_created.emit("rec" if self.video else "trim", output_path)
            clip_len = format_time_ms(max(0, self._end_ms - self._start_ms))
            clip_name = Path(output_path).name if output_path else "Аудиофрагмент"
            self.activity_logged.emit(
                "video_cut" if self.video else "〰",
                clip_name,
                "Нарезка видео" if self.video else "Нарезка аудио",
                clip_len,
                (lambda fp=output_path: open_in_explorer(fp, select_file=True)) if output_path else None,
            )
            show_toast(
                "Фрагмент сохранён",
                f"{clip_name} ({clip_len})",
                kind="success",
                action_label="Открыть" if safe_is_file(output_path) else "",
                on_action=(lambda fp=output_path: open_file_default(fp)) if safe_is_file(output_path) else None,
            )
        else:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self._set_banner(message, "error")
            show_toast("Ошибка нарезки видео" if self.video else "Ошибка нарезки аудио", message, kind="error")

    def _on_trim_thread_done(self) -> None:
        self._trim_worker.deleteLater()
        self._trim_worker = None
        self._update_controls_state()

    def cancel_work(self) -> None:
        if self._trim_worker is not None and self._trim_worker.isRunning():
            self._set_banner("Остановка сохранения...", "warning")
            self.cancel_btn.setEnabled(False)
            self._trim_worker.cancel()

    def stop_playback(self) -> None:
        self._preview_clip_mode = False
        self._poll_timer.stop()
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()

    def wait_for_stop(self) -> None:
        self.stop_playback()
        self._player.setSource(QUrl())
        if self._waveform_worker is not None and self._waveform_worker.isRunning():
            self._waveform_worker.cancel()
            self._waveform_worker.wait(3000)
        if self._trim_worker is not None and self._trim_worker.isRunning():
            self._trim_worker.cancel()
            self._trim_worker.wait(5000)

    def is_busy(self) -> bool:
        return self._trim_worker is not None

    def _open_result_folder(self) -> None:
        folder = self._output_dir()
        if folder:
            ensure_and_open_dir(folder)

    def _update_controls_state(self) -> None:
        busy = self.is_busy()
        has_media = bool(self._file_path and self._duration_ms > 0 and (self.video or self._has_audio))
        self.source.mode.setEnabled(not busy)
        self.source.library.setEnabled(not busy)
        self.timeline.setEnabled(not busy)
        self.player_card.setVisible(bool(self._file_path))
        self.export_card.setVisible(has_media)
        self.save_clip_btn.setVisible(has_media)
        self.cancel_btn.setVisible(busy)
        if self.video:
            self.mute_cb.setEnabled(not busy and self._has_audio)

        self.open_file_btn.setEnabled(not busy)
        self.play_btn.setEnabled(has_media and not busy)
        self.back5_btn.setEnabled(has_media and not busy)
        self.fwd5_btn.setEnabled(has_media and not busy)
        self.preview_clip_btn.setEnabled(has_media and not busy)
        self.mark_start_btn.setEnabled(has_media and not busy)
        self.mark_end_btn.setEnabled(has_media and not busy)
        self.start_edit.setEnabled(has_media and not busy)
        self.end_edit.setEnabled(has_media and not busy)
        self.start_minus_btn.setEnabled(has_media and not busy)
        self.start_plus_btn.setEnabled(has_media and not busy)
        self.end_minus_btn.setEnabled(has_media and not busy)
        self.end_plus_btn.setEnabled(has_media and not busy)
        self.reset_range_btn.setEnabled(has_media and not busy)

        self.output_name_edit.setEnabled(has_media and not busy)
        self.bitrate_combo.setEnabled(not busy)

        self.save_clip_btn.setEnabled(has_media and not busy)
        self.cancel_btn.setEnabled(busy)

        folder = self._output_dir()
        self.open_folder_btn.setToolTip(folder)
        self.open_folder_btn.setEnabled(bool(folder))


class AudioTrimTab(MediaTrimTab):
    """Save the selected audio track as MP3."""


class VideoTrimTab(MediaTrimTab):
    """Preview video and export the selected range as MP4."""

    video = True
