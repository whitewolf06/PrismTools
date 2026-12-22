"""Video -> MP3 workspace with unified storage rules and adaptive YouTube/WhiteKit library picker."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .config import (
    BITRATE_OPTIONS,
    VIDEO_EXTENSIONS,
    WORKSPACE_SUBDIRS,
    AppSettings,
    open_in_explorer,
    safe_is_dir,
    safe_is_file,
    save_settings,
)
from .icons import SkeuoIconLabel, bind_icon, get_icon
from .media_library import MediaItem, MediaLibraryService, format_file_size
from .styles import CollapsibleSection, FlowLayout, TechnicalLogSection, get_theme, make_card
from .toast import show_toast
from .workers import AudioExtractWorker


def _short_path(path_str: str, max_len: int = 38) -> str:
    if len(path_str) <= max_len:
        return path_str
    p = Path(path_str)
    parts = p.parts
    if len(parts) >= 3:
        tail = str(Path(*parts[-2:]))
        if len(tail) + 5 <= max_len:
            return f"{parts[0]}…\\{tail}"
    return "…" + path_str[-(max_len - 1) :]


def _collect_video_paths(paths: list[str]) -> tuple[list[str], int]:
    """Expand dropped files/folders into video file paths and count skipped files."""
    accepted: list[str] = []
    skipped = 0

    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and child.suffix.lower() in VIDEO_EXTENSIONS:
                    accepted.append(str(child))
        elif p.is_file():
            if p.suffix.lower() in VIDEO_EXTENSIONS:
                accepted.append(str(p))
            else:
                skipped += 1
    return accepted, skipped


class DropZoneFrame(QFrame):
    """Visual drag-and-drop area with click-to-browse button."""

    files_dropped = Signal(list)
    select_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setProperty("dragActive", False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Перетащите видеофайлы сюда")
        title.setObjectName("DropTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        hint = QLabel("Поддерживаются MP4, MKV, MOV, AVI, WebM и другие видеоформаты")
        hint.setObjectName("MutedLabel")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)

        btn_row = QHBoxLayout()
        btn_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.browse_btn = QPushButton("Выбрать файлы...")
        self.browse_btn.setObjectName("SoftButton")
        self.browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_btn.clicked.connect(self.select_clicked.emit)
        btn_row.addWidget(self.browse_btn)
        layout.addLayout(btn_row)

    def set_drag_active(self, active: bool) -> None:
        if self.property("dragActive") != active:
            self.setProperty("dragActive", active)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.set_drag_active(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self.set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self.set_drag_active(False)
        urls = event.mimeData().urls()
        local_paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if local_paths:
            self.files_dropped.emit(local_paths)
            event.acceptProposedAction()
        else:
            event.ignore()


class VideoToMp3Tab(QWidget):
    """Focused batch Video -> MP3 workspace with adaptive YouTube library picker."""

    send_to_trim_requested = Signal(str)
    open_settings_requested = Signal(str)  # "audio"
    queue_count_changed = Signal(int)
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

        self._files: list[str] = []
        self._row_states: list[str] = []
        self._library_videos: list[MediaItem] = []
        self._auto_expanded_lib = False
        self._worker: Optional[AudioExtractWorker] = None
        self._last_result_file: str = ""
        self._last_result_dir: str = ""
        self._loading = False
        self._theme = get_theme(settings.ui_theme, settings.ui_accent)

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
        root.setSpacing(11)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # 1. Drop zone
        self.drop_zone = DropZoneFrame()
        self.drop_zone.files_dropped.connect(self._on_paths_dropped)
        self.drop_zone.select_clicked.connect(self._select_files)
        root.addWidget(self.drop_zone)

        # 2. Adaptive YouTube / WhiteKit Library Video Picker
        self.lib_section = CollapsibleSection("Видео из YouTube / библиотеки PrismTools (0)", expanded=False)
        lib_top = QHBoxLayout()
        lib_top.setSpacing(8)
        lib_hint = QLabel("Нажмите «+ В очередь», чтобы извлечь звук без поиска файла в Проводнике")
        lib_hint.setObjectName("MutedLabel")
        lib_top.addWidget(lib_hint, stretch=1)

        self.lib_add_all_btn = QPushButton("+ Добавить все")
        self.lib_add_all_btn.setObjectName("SoftSmallButton")
        self.lib_add_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lib_add_all_btn.clicked.connect(self._add_all_library_videos)
        lib_top.addWidget(self.lib_add_all_btn)

        self.lib_refresh_btn = QPushButton()
        self.lib_refresh_btn.setObjectName("SmallButton")
        self.lib_refresh_btn.setFixedSize(34, 30)
        self.lib_refresh_btn.setIcon(get_icon("refresh", 20, self.settings.ui_theme, self.settings.ui_accent))
        self.lib_refresh_btn.setIconSize(QSize(20, 20))
        self.lib_refresh_btn.setToolTip("Обновить список видео из папки YouTube")
        self.lib_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lib_refresh_btn.clicked.connect(self.refresh_library_suggestions)
        lib_top.addWidget(self.lib_refresh_btn)
        self.lib_section.content_layout.addLayout(lib_top)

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
        self.lib_section.content_layout.addWidget(self.lib_scroll)
        root.addWidget(self.lib_section)

        # 3. File queue header + table
        list_header = QHBoxLayout()
        list_header.setContentsMargins(2, 0, 2, 0)
        self.count_label = QLabel("Очередь файлов (0)")
        self.count_label.setObjectName("SectionTitle")
        list_header.addWidget(self.count_label)
        list_header.addStretch()

        self.clear_list_btn = QPushButton("Очистить список")
        bind_icon(self.clear_list_btn, "clear", 17, variant="action")
        self.clear_list_btn.setObjectName("SmallButton")
        self.clear_list_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_list_btn.clicked.connect(self._clear_files)
        list_header.addWidget(self.clear_list_btn)
        root.addLayout(list_header)

        self.file_table = QTableWidget(0, 3)
        self.file_table.setHorizontalHeaderLabels(["ФАЙЛ", "СТАТУС", ""])
        self.file_table.verticalHeader().setVisible(False)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.file_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.file_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.file_table.setAcceptDrops(False)
        self.file_table.setAlternatingRowColors(False)
        self.file_table.setMinimumHeight(145)

        header = self.file_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.file_table.setColumnWidth(1, 210)
        self.file_table.setColumnWidth(2, 42)
        root.addWidget(self.file_table)

        # 4. Compact Bitrate + Output folder summary strip (wraps cleanly on narrow windows)
        opts_card = make_card()
        oc = FlowLayout(opts_card, h_spacing=10, v_spacing=8)
        oc.setContentsMargins(15, 11, 15, 11)

        br_grp = QWidget()
        bg = QHBoxLayout(br_grp)
        bg.setContentsMargins(0, 0, 0, 0)
        bg.setSpacing(8)
        br_label = QLabel("Битрейт MP3:")
        br_label.setObjectName("SectionTitle")
        bg.addWidget(br_label)

        self.bitrate_combo = QComboBox()
        self.bitrate_combo.setMinimumWidth(165)
        for br in BITRATE_OPTIONS:
            suffix = " (по умолч.)" if br == 192 else ""
            self.bitrate_combo.addItem(f"{br} кбит/с{suffix}", br)
        self.bitrate_combo.currentIndexChanged.connect(self._on_bitrate_changed)
        bg.addWidget(self.bitrate_combo)
        oc.addWidget(br_grp)

        dir_grp = QWidget()
        dg = QHBoxLayout(dir_grp)
        dg.setContentsMargins(0, 0, 0, 0)
        dg.setSpacing(6)
        dg.addWidget(SkeuoIconLabel("folder", 24))
        self.folder_pill = QLabel("")
        self.folder_pill.setObjectName("TagNeutral")
        dg.addWidget(self.folder_pill)
        oc.addWidget(dir_grp)

        self.settings_btn = QPushButton(" Папка сохранения")
        self.settings_btn.setObjectName("GhostButton")
        bind_icon(self.settings_btn, "settings", 22)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(lambda: self.open_settings_requested.emit("audio"))
        oc.addWidget(self.settings_btn)
        root.addWidget(opts_card)

        # 5. Progress & Status card
        prog_card = make_card()
        prog_layout = QVBoxLayout(prog_card)
        prog_layout.setContentsMargins(15, 11, 15, 12)
        prog_layout.setSpacing(8)

        status_row = QHBoxLayout()
        status_row.setSpacing(10)
        self.status_label = QLabel("Добавьте видеофайлы или выберите скачанные ролики из библиотеки выше.")
        self.status_label.setObjectName("BannerNormal")
        self.status_label.setWordWrap(True)
        status_row.addWidget(self.status_label, stretch=1)

        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("PercentLabel")
        status_row.addWidget(self.percent_label)
        prog_layout.addLayout(status_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        prog_layout.addWidget(self.progress_bar)
        root.addWidget(prog_card)

        # 6. Action buttons row
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.convert_btn = QPushButton("Конвертировать в MP3")
        bind_icon(self.convert_btn, "media_audio", 17, variant="on_accent")
        self.convert_btn.setObjectName("PrimaryButton")
        self.convert_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.convert_btn.clicked.connect(self._start_conversion)
        actions.addWidget(self.convert_btn)

        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_work)
        actions.addWidget(self.cancel_btn)

        actions.addStretch()

        self.trim_result_btn = QPushButton("Нарезать…")
        bind_icon(self.trim_result_btn, "cut", 17, variant="action")
        self.trim_result_btn.setObjectName("SoftButton")
        self.trim_result_btn.setToolTip("Открыть готовый MP3 в «Нарезке аудио»")
        self.trim_result_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trim_result_btn.clicked.connect(self._send_result_to_trim)
        actions.addWidget(self.trim_result_btn)

        self.open_folder_btn = QPushButton(" Открыть папку")
        bind_icon(self.open_folder_btn, "folder", 22)
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.clicked.connect(self._open_result_folder)
        actions.addWidget(self.open_folder_btn)
        root.addLayout(actions)

        # 7. Expandable technical log
        self.tech_log = TechnicalLogSection()
        root.addWidget(self.tech_log)
        root.addStretch(1)

    # ---------- Cross-Tool Library Suggestions ----------
    def refresh_library_suggestions(self) -> None:
        if self.media_library is None:
            self._library_videos = []
        else:
            self._library_videos = self.media_library.list_videos_for_mp3(limit=16)

        n = len(self._library_videos)
        self.lib_section._title = f"Видео из YouTube / библиотеки PrismTools ({n})"
        self.lib_section.set_expanded(self.lib_section.is_expanded())

        if n > 0 and not self._auto_expanded_lib:
            self._auto_expanded_lib = True
            self.lib_section.set_expanded(True)

        self._render_library_suggestions()

    def _render_library_suggestions(self) -> None:
        while self.lib_list_layout.count():
            child = self.lib_list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        queued = {str(Path(p).resolve()).lower() for p in self._files}
        busy = self.is_busy()
        self.lib_add_all_btn.setEnabled(bool(self._library_videos) and not busy)

        if not self._library_videos:
            empty = QLabel(
                "В папке YouTube пока нет видеофайлов. Скачайте ролик в разделе «YouTube» — "
                "он сразу появится здесь для быстрого извлечения MP3."
            )
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            empty.setContentsMargins(6, 6, 6, 6)
            self.lib_list_layout.addWidget(empty)
            self.lib_scroll.setFixedHeight(44)
            return

        for item in self._library_videos:
            row_card = QFrame()
            row_card.setObjectName("Card")
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(10, 6, 10, 6)
            rl.setSpacing(8)

            ic = SkeuoIconLabel("record" if item.category == "rec" else "youtube", 26)
            rl.addWidget(ic)

            name_lbl = QLabel(item.name)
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
                norm_key = str(item.path.resolve()).lower()
            except OSError:
                norm_key = str(item.path).lower()
            in_queue = norm_key in queued

            add_btn = QPushButton("✓ В очереди" if in_queue else "+ В очередь")
            add_btn.setObjectName("SmallButton" if in_queue else "SoftSmallButton")
            add_btn.setEnabled(not in_queue and not busy)
            add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            add_btn.clicked.connect(lambda _c=False, p=str(item.path): self._add_files([p]))
            rl.addWidget(add_btn)

            self.lib_list_layout.addWidget(row_card)

        visible_rows = min(3, len(self._library_videos))
        self.lib_scroll.setFixedHeight(visible_rows * 46 + 8)

    def _add_all_library_videos(self) -> None:
        if self.is_busy() or not self._library_videos:
            return
        self._add_files([str(item.path) for item in self._library_videos])

    def sync_from_settings(self) -> None:
        self._loading = True
        try:
            idx = self.bitrate_combo.findData(self.settings.mp3_bitrate)
            if idx >= 0:
                self.bitrate_combo.setCurrentIndex(idx)
        finally:
            self._loading = False

        mode = self.settings.mp3_output_mode
        if mode == "source":
            self.folder_pill.setText("Папка исходного файла")
            self.folder_pill.setToolTip("Готовый MP3 сохраняется рядом с каждым исходным видео")
        elif mode == "workspace":
            target = self.settings.get_mp3_dir()
            self.folder_pill.setText(f"Общая (\\{WORKSPACE_SUBDIRS['mp3']})")
            self.folder_pill.setToolTip(target)
        else:
            target = self.settings.get_mp3_dir()
            self.folder_pill.setText(_short_path(target))
            self.folder_pill.setToolTip(target)
        self._update_controls_state()

    def _on_bitrate_changed(self) -> None:
        if self._loading:
            return
        self.settings.mp3_bitrate = int(self.bitrate_combo.currentData())
        save_settings(self.settings)

    def _set_banner(self, text: str, kind: str = "normal") -> None:
        names = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.status_label.setText(text)
        self.status_label.setObjectName(names.get(kind, "BannerNormal"))
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    # Drag & Drop anywhere on the page
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if not self.is_busy() and event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drop_zone.set_drag_active(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self.drop_zone.set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self.drop_zone.set_drag_active(False)
        if self.is_busy():
            event.ignore()
            return
        local_paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if local_paths:
            self._on_paths_dropped(local_paths)
            event.acceptProposedAction()
        else:
            event.ignore()

    def _select_files(self) -> None:
        if self.is_busy():
            return
        ext_list = " ".join(f"*{ext}" for ext in sorted(VIDEO_EXTENSIONS))
        start_dir = self.settings.get_youtube_dir() if safe_is_dir(self.settings.get_youtube_dir()) else ""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Выберите видеофайлы",
            start_dir,
            f"Видеофайлы ({ext_list});;Все файлы (*.*)",
        )
        if files:
            self._add_files(files)

    def _on_paths_dropped(self, paths: list[str]) -> None:
        if self.is_busy():
            return
        accepted, skipped = _collect_video_paths(paths)
        added = self._add_files(accepted)
        if skipped > 0 and added == 0:
            self._set_banner(
                "Перетащенные файлы не похожи на видео. Выберите видеофайлы (MP4, MKV, MOV, AVI, WebM и др.).",
                "warning",
            )
        elif skipped > 0:
            self._set_banner(
                f"Добавлено видеофайлов: {added}. Пропущено неподдерживаемых файлов: {skipped}.",
                "warning",
            )

    def _add_files(self, paths: list[str]) -> int:
        existing = {str(Path(p).resolve()).lower() for p in self._files}
        added = 0
        for p in paths:
            norm = str(Path(p).resolve())
            if norm.lower() in existing:
                continue
            existing.add(norm.lower())
            self._files.append(norm)
            self._row_states.append("idle")
            self._append_table_row(norm)
            added += 1

        self.count_label.setText(f"Очередь файлов ({len(self._files)})")
        self.queue_count_changed.emit(len(self._files))
        if added > 0:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self._set_banner(
                f"Готово к конвертации файлов: {len(self._files)}. Нажмите «Конвертировать в MP3».",
                "normal",
            )
            self._render_library_suggestions()
        self._update_controls_state()
        return added

    def _status_color(self, state: str) -> QColor:
        mapping = {
            "idle": self._theme["text_2"],
            "running": self._theme["accent"],
            "done": self._theme["ok_text"],
            "cancelled": self._theme["warn_text"],
            "error": self._theme["err_text"],
        }
        return QColor(mapping.get(state, self._theme["text_2"]))

    def apply_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        self._theme = get_theme(theme_name, accent_name)
        self.lib_refresh_btn.setIcon(get_icon("refresh", 20, theme_name, accent_name))
        for row, state in enumerate(self._row_states):
            item = self.file_table.item(row, 1)
            if item is not None:
                item.setForeground(self._status_color(state))

    def _append_table_row(self, file_path: str) -> None:
        row = self.file_table.rowCount()
        self.file_table.insertRow(row)
        p = Path(file_path)

        name_item = QTableWidgetItem(p.name)
        name_item.setToolTip(str(p))
        self.file_table.setItem(row, 0, name_item)

        status_item = QTableWidgetItem("Ожидает")
        status_item.setForeground(self._status_color("idle"))
        self.file_table.setItem(row, 1, status_item)

        rm_btn = QPushButton("✕")
        rm_btn.setObjectName("SmallButton")
        rm_btn.setToolTip("Убрать из списка")
        rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rm_btn.clicked.connect(lambda _checked=False, path=file_path: self._remove_file_by_path(path))
        self.file_table.setCellWidget(row, 2, rm_btn)
        self.file_table.setRowHeight(row, 38)

    def _remove_file_by_path(self, file_path: str) -> None:
        if self.is_busy():
            return
        if file_path in self._files:
            idx = self._files.index(file_path)
            self._files.pop(idx)
            if idx < len(self._row_states):
                self._row_states.pop(idx)
            self.file_table.removeRow(idx)
            self.count_label.setText(f"Очередь файлов ({len(self._files)})")
            self.queue_count_changed.emit(len(self._files))
            self._render_library_suggestions()
            self._update_controls_state()

    def _clear_files(self) -> None:
        if self.is_busy():
            return
        self._files.clear()
        self._row_states.clear()
        self.file_table.setRowCount(0)
        self.count_label.setText("Очередь файлов (0)")
        self.queue_count_changed.emit(0)
        self.progress_bar.setValue(0)
        self.percent_label.setText("0%")
        self._set_banner("Добавьте видеофайлы или выберите скачанные ролики из библиотеки выше.", "normal")
        self._render_library_suggestions()
        self._update_controls_state()

    def _start_conversion(self) -> None:
        if self.is_busy() or not self._files:
            return

        use_source = self.settings.mp3_output_mode == "source"
        target_dir = "" if use_source else self.settings.get_mp3_dir()
        if not use_source:
            if not target_dir:
                self._set_banner("Укажите папку сохранения в разделе «Настройки».", "warning")
                return
            try:
                Path(target_dir).mkdir(parents=True, exist_ok=True)
            except OSError:
                pass

        for row in range(self.file_table.rowCount()):
            if row < len(self._row_states):
                self._row_states[row] = "idle"
            item = self.file_table.item(row, 1)
            if item:
                item.setText("Ожидает")
                item.setForeground(self._status_color("idle"))
                item.setToolTip("")

        self._last_result_file = ""
        self._last_result_dir = ""
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.percent_label.setText("0%")
        self.tech_log.clear()
        self._set_banner("Подготовка к конвертации...", "normal")

        bitrate = int(self.bitrate_combo.currentData())
        self._worker = AudioExtractWorker(
            files=self._files,
            bitrate=bitrate,
            use_source_dir=use_source,
            custom_dir=target_dir,
            parent=self,
        )
        self._worker.file_started.connect(self._on_file_started)
        self._worker.file_progress.connect(self._on_file_progress)
        self._worker.file_finished.connect(self._on_file_finished)
        self._worker.overall_progress.connect(self._on_overall_progress)
        self._worker.log_line.connect(self.tech_log.append_line)
        self._worker.batch_finished.connect(self._on_batch_finished)
        self._worker.finished.connect(self._on_worker_thread_done)

        self._update_controls_state()
        self._worker.start()

    def _on_file_started(self, row: int, _filename: str) -> None:
        if row < len(self._row_states):
            self._row_states[row] = "running"
        item = self.file_table.item(row, 1)
        if item:
            item.setText("Конвертация… 0%")
            item.setForeground(self._status_color("running"))
        self.file_table.scrollToItem(self.file_table.item(row, 0))

    def _on_file_progress(self, row: int, percent: int) -> None:
        if row < len(self._row_states):
            self._row_states[row] = "running"
        item = self.file_table.item(row, 1)
        if item:
            item.setText(f"Конвертация… {percent}%")
            item.setForeground(self._status_color("running"))

    def _on_file_finished(self, row: int, state: str, message: str, output_path: str) -> None:
        if row < len(self._row_states):
            self._row_states[row] = state
        item = self.file_table.item(row, 1)
        if not item:
            return
        if state == "done":
            item.setText("Готово ✓")
            item.setForeground(self._status_color("done"))
            item.setToolTip(f"Сохранено: {output_path}")
            if output_path:
                self.media_created.emit("mp3", output_path)
        elif state == "cancelled":
            item.setText("Отменено")
            item.setForeground(self._status_color("cancelled"))
            item.setToolTip("")
        else:
            short = message if len(message) <= 34 else message[:31] + "..."
            item.setText(f"Ошибка: {short}")
            item.setForeground(self._status_color("error"))
            item.setToolTip(message)

    def _on_overall_progress(self, percent: int, status_text: str) -> None:
        clamped = max(0, min(100, percent))
        self.progress_bar.setValue(clamped)
        self.percent_label.setText(f"{clamped}%")
        self._set_banner(status_text, "normal")

    def _on_batch_finished(
        self,
        ok_count: int,
        err_count: int,
        cancelled: bool,
        last_file: str,
        last_dir: str,
    ) -> None:
        self._last_result_file = last_file
        self._last_result_dir = last_dir

        if cancelled:
            if ok_count > 0:
                self._set_banner(
                    f"Конвертация отменена. Успешно сохранено файлов до отмены: {ok_count}.",
                    "warning",
                )
            else:
                self._set_banner("Конвертация отменена пользователем.", "warning")
            show_toast("Конвертация в MP3 отменена", kind="warning", duration_ms=2600)
        elif err_count == 0 and ok_count > 0:
            self.progress_bar.setValue(100)
            self.percent_label.setText("100%")
            if ok_count == 1 and last_file:
                self._set_banner(f"Готово! MP3 сохранён: {Path(last_file).name}", "success")
                title = Path(last_file).name
            else:
                self._set_banner(f"Готово! Успешно конвертировано файлов: {ok_count}.", "success")
                title = f"Конвертировано MP3: {ok_count} шт."
            reveal_cb = (
                lambda fp=last_file, fd=last_dir: open_in_explorer(fp, select_file=True)
                if safe_is_file(fp)
                else open_in_explorer(fd)
            )
            self.activity_logged.emit(
                "♫",
                title,
                "Видео → MP3",
                f"{self.settings.mp3_bitrate} кбит/с",
                reveal_cb,
            )
            show_toast(
                "MP3 готов",
                title,
                kind="success",
                action_label="В папку",
                on_action=reveal_cb,
            )
        elif ok_count > 0 and err_count > 0:
            self._set_banner(
                f"Завершено с ошибками: успешно {ok_count}, ошибок {err_count}. "
                "Подробности смотрите в таблице и техническом логе ниже.",
                "warning",
            )
            show_toast(
                "Конвертация завершена с ошибками",
                f"Успешно: {ok_count}, ошибок: {err_count}",
                kind="warning",
            )
        else:
            self._set_banner(
                "Не удалось конвертировать выбранные файлы. Раскройте «Технический лог» ниже.",
                "error",
            )
            show_toast("Ошибка конвертации MP3", "Подробности доступны в техническом логе.", kind="error")

    def _on_worker_thread_done(self) -> None:
        self._worker = None
        self._render_library_suggestions()
        self._update_controls_state()

    def cancel_work(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._set_banner("Остановка конвертации...", "warning")
            self.cancel_btn.setEnabled(False)
            self._worker.cancel()

    def wait_for_stop(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)

    def is_busy(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _send_result_to_trim(self) -> None:
        if safe_is_file(self._last_result_file):
            self.send_to_trim_requested.emit(self._last_result_file)

    def _open_result_folder(self) -> None:
        if safe_is_file(self._last_result_file):
            open_in_explorer(self._last_result_file, select_file=(len(self._files) == 1))
            return
        if safe_is_dir(self._last_result_dir):
            open_in_explorer(self._last_result_dir)
            return
        if self.settings.mp3_output_mode != "source":
            target = Path(self.settings.get_mp3_dir())
            try:
                target.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
            if safe_is_dir(target):
                open_in_explorer(target)
                return
        if self._files:
            parent_dir = Path(self._files[0]).parent
            if safe_is_dir(parent_dir):
                open_in_explorer(parent_dir)

    def _update_controls_state(self) -> None:
        busy = self.is_busy()
        has_files = len(self._files) > 0

        self.drop_zone.browse_btn.setEnabled(not busy)
        self.clear_list_btn.setEnabled(not busy and has_files)
        self.bitrate_combo.setEnabled(not busy)
        self.lib_add_all_btn.setEnabled(bool(self._library_videos) and not busy)

        for row in range(self.file_table.rowCount()):
            w = self.file_table.cellWidget(row, 2)
            if w is not None:
                w.setEnabled(not busy)

        self.convert_btn.setEnabled(not busy and has_files)
        self.cancel_btn.setEnabled(busy)

        can_trim = bool(safe_is_file(self._last_result_file) and not busy)
        self.trim_result_btn.setEnabled(can_trim)

        can_open = bool(
            safe_is_dir(self._last_result_dir)
            or self.settings.mp3_output_mode != "source"
            or (has_files and safe_is_dir(Path(self._files[0]).parent))
        )
        self.open_folder_btn.setEnabled(can_open)
