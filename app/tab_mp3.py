"""Tab 1: Local Video -> MP3 audio extraction with Drag & Drop."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .config import (
    BITRATE_OPTIONS,
    VIDEO_EXTENSIONS,
    AppSettings,
    open_in_explorer,
    safe_is_dir,
    safe_is_file,
    save_settings,
)
from .styles import TechnicalLogSection, get_theme, make_card
from .workers import AudioExtractWorker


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
    """Tab widget for batch video-to-MP3 conversion."""

    send_to_trim_requested = Signal(str)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.setAcceptDrops(True)

        self._files: list[str] = []
        self._row_states: list[str] = []  # "idle" | "running" | "done" | "error" | "cancelled"
        self._worker: Optional[AudioExtractWorker] = None
        self._last_result_file: str = ""
        self._last_result_dir: str = ""
        self._loading = False
        self._theme = get_theme(settings.ui_theme)

        self._build_ui()
        self._load_from_settings()
        self._update_controls_state()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        # 1. Drop zone
        self.drop_zone = DropZoneFrame()
        self.drop_zone.files_dropped.connect(self._on_paths_dropped)
        self.drop_zone.select_clicked.connect(self._select_files)
        root.addWidget(self.drop_zone)

        # 2. File list header + table
        list_header = QHBoxLayout()
        list_header.setContentsMargins(2, 0, 2, 0)
        self.count_label = QLabel("Список файлов (0)")
        self.count_label.setObjectName("SectionTitle")
        list_header.addWidget(self.count_label)
        list_header.addStretch()

        self.clear_list_btn = QPushButton("Очистить список")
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
        self.file_table.setMinimumHeight(135)

        header = self.file_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.file_table.setColumnWidth(1, 210)
        self.file_table.setColumnWidth(2, 42)
        root.addWidget(self.file_table, stretch=1)

        # 3. Settings card
        settings_card = make_card()
        sc_layout = QVBoxLayout(settings_card)
        sc_layout.setContentsMargins(14, 12, 14, 12)
        sc_layout.setSpacing(10)

        # Bitrate row
        br_row = QHBoxLayout()
        br_row.setSpacing(10)
        br_label = QLabel("Битрейт MP3:")
        br_label.setObjectName("SectionTitle")
        br_row.addWidget(br_label)

        self.bitrate_combo = QComboBox()
        self.bitrate_combo.setMinimumWidth(190)
        for br in BITRATE_OPTIONS:
            suffix = " (по умолчанию)" if br == 192 else ""
            self.bitrate_combo.addItem(f"{br} кбит/с{suffix}", br)
        self.bitrate_combo.currentIndexChanged.connect(self._on_settings_changed)
        br_row.addWidget(self.bitrate_combo)
        br_row.addStretch()
        sc_layout.addLayout(br_row)

        # Output folder mode
        out_title = QLabel("Папка сохранения:")
        out_title.setObjectName("SectionTitle")
        sc_layout.addWidget(out_title)

        radio_row = QHBoxLayout()
        radio_row.setSpacing(18)
        self.folder_mode_group = QButtonGroup(self)
        self.source_dir_radio = QRadioButton("Папка исходного файла")
        self.custom_dir_radio = QRadioButton("Своя папка")
        self.folder_mode_group.addButton(self.source_dir_radio)
        self.folder_mode_group.addButton(self.custom_dir_radio)
        self.source_dir_radio.toggled.connect(self._on_folder_mode_toggled)
        radio_row.addWidget(self.source_dir_radio)
        radio_row.addWidget(self.custom_dir_radio)
        radio_row.addStretch()
        sc_layout.addLayout(radio_row)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.custom_dir_edit = QLineEdit()
        self.custom_dir_edit.setReadOnly(True)
        self.custom_dir_edit.setPlaceholderText("Выберите папку для сохранения MP3...")
        dir_row.addWidget(self.custom_dir_edit, stretch=1)

        self.browse_dir_btn = QPushButton("Обзор...")
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_dir_btn.clicked.connect(self._choose_output_dir)
        dir_row.addWidget(self.browse_dir_btn)
        sc_layout.addLayout(dir_row)

        root.addWidget(settings_card)

        # 4. Progress & Status card
        prog_card = make_card()
        prog_layout = QVBoxLayout(prog_card)
        prog_layout.setContentsMargins(14, 10, 14, 12)
        prog_layout.setSpacing(8)

        status_row = QHBoxLayout()
        status_row.setSpacing(10)
        self.status_label = QLabel("Добавьте один или несколько видеофайлов для конвертации.")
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

        # 5. Action buttons row
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.convert_btn = QPushButton("Конвертировать в MP3")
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
        self.trim_result_btn.setObjectName("SoftButton")
        self.trim_result_btn.setToolTip("Открыть готовый MP3 во вкладке «Нарезка аудио»")
        self.trim_result_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trim_result_btn.clicked.connect(self._send_result_to_trim)
        actions.addWidget(self.trim_result_btn)

        self.open_folder_btn = QPushButton("Открыть папку с результатом")
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.clicked.connect(self._open_result_folder)
        actions.addWidget(self.open_folder_btn)

        root.addLayout(actions)

        # 6. Expandable technical log
        self.tech_log = TechnicalLogSection()
        root.addWidget(self.tech_log)

    def _load_from_settings(self) -> None:
        self._loading = True
        try:
            idx = self.bitrate_combo.findData(self.settings.mp3_bitrate)
            if idx >= 0:
                self.bitrate_combo.setCurrentIndex(idx)
            self.custom_dir_edit.setText(self.settings.mp3_custom_dir)
            if self.settings.mp3_use_source_dir:
                self.source_dir_radio.setChecked(True)
            else:
                self.custom_dir_radio.setChecked(True)
        finally:
            self._loading = False
        self._sync_custom_dir_enabled()

    def _on_settings_changed(self) -> None:
        if self._loading:
            return
        self.settings.mp3_bitrate = int(self.bitrate_combo.currentData())
        self.settings.mp3_use_source_dir = self.source_dir_radio.isChecked()
        self.settings.mp3_custom_dir = self.custom_dir_edit.text().strip()
        save_settings(self.settings)

    def _on_folder_mode_toggled(self) -> None:
        self._sync_custom_dir_enabled()
        self._on_settings_changed()
        self._update_controls_state()

    def _sync_custom_dir_enabled(self) -> None:
        use_custom = self.custom_dir_radio.isChecked()
        self.custom_dir_edit.setEnabled(use_custom and not self.is_busy())
        self.browse_dir_btn.setEnabled(not self.is_busy())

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

    # Support Drag & Drop anywhere on the tab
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
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Выберите видеофайлы",
            "",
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

        self.count_label.setText(f"Список файлов ({len(self._files)})")
        if added > 0:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self._set_banner(
                f"Готово к конвертации файлов: {len(self._files)}. Нажмите «Конвертировать в MP3».",
                "normal",
            )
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

    def apply_theme(self, theme_name: str) -> None:
        self._theme = get_theme(theme_name)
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
            self.count_label.setText(f"Список файлов ({len(self._files)})")
            self._update_controls_state()

    def _clear_files(self) -> None:
        if self.is_busy():
            return
        self._files.clear()
        self._row_states.clear()
        self.file_table.setRowCount(0)
        self.count_label.setText("Список файлов (0)")
        self.progress_bar.setValue(0)
        self.percent_label.setText("0%")
        self._set_banner("Добавьте один или несколько видеофайлов для конвертации.", "normal")
        self._update_controls_state()

    def _choose_output_dir(self) -> None:
        if self.is_busy():
            return
        start_dir = self.custom_dir_edit.text().strip() or self.settings.mp3_custom_dir
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для сохранения MP3", start_dir)
        if chosen:
            self.custom_dir_edit.setText(chosen)
            self.custom_dir_radio.setChecked(True)
            self._on_settings_changed()
            self._update_controls_state()

    def _start_conversion(self) -> None:
        if self.is_busy() or not self._files:
            return

        use_source = self.source_dir_radio.isChecked()
        custom_dir = self.custom_dir_edit.text().strip()
        if not use_source and not custom_dir:
            self._set_banner("Укажите папку для сохранения или выберите «Папка исходного файла».", "warning")
            return

        # Reset row statuses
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
            custom_dir=custom_dir,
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
        elif err_count == 0 and ok_count > 0:
            self.progress_bar.setValue(100)
            self.percent_label.setText("100%")
            if ok_count == 1 and last_file:
                self._set_banner(
                    f"Готово! MP3 сохранён: {Path(last_file).name}",
                    "success",
                )
            else:
                self._set_banner(
                    f"Готово! Успешно конвертировано файлов: {ok_count}.",
                    "success",
                )
        elif ok_count > 0 and err_count > 0:
            self._set_banner(
                f"Завершено с ошибками: успешно {ok_count}, ошибок {err_count}. "
                "Подробности смотрите в таблице и техническом логе ниже.",
                "warning",
            )
        else:
            self._set_banner(
                "Не удалось конвертировать выбранные файлы. Наведите на статус или раскройте «Технический лог» ниже.",
                "error",
            )

    def _on_worker_thread_done(self) -> None:
        self._worker = None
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
        if self.custom_dir_radio.isChecked() and safe_is_dir(self.custom_dir_edit.text().strip()):
            open_in_explorer(self.custom_dir_edit.text().strip())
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
        self.source_dir_radio.setEnabled(not busy)
        self.custom_dir_radio.setEnabled(not busy)
        self._sync_custom_dir_enabled()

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
            or (self.custom_dir_radio.isChecked() and safe_is_dir(self.custom_dir_edit.text().strip()))
            or (has_files and safe_is_dir(Path(self._files[0]).parent))
        )
        self.open_folder_btn.setEnabled(can_open)
