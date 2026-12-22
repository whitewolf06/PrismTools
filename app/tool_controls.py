"""Shared Qt controls for capture and file-based tools."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from .config import open_file_default, open_in_explorer, safe_is_file
from .i18n import tr
from .quick_controls import command
from .styles import SegmentedControl
from .toast import show_toast


def icon_action(title, icon, callback):
    btn = command("", icon, callback, role="QuickIcon", size=20, tip=title)
    btn.setFixedSize(34, 34)
    return btn


def remove_action(title, callback):
    btn = command("", "close", callback, role="RemoveItem", size=18, variant="danger", tip=title)
    btn.setFixedSize(30, 30)
    return btn


class FileLabel(QLabel):
    """Keep the extension and the end of long file names visible."""

    def __init__(self, name="", role="SectionTitle"):
        super().__init__()
        self.setObjectName(role)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.set_name(name)

    def set_name(self, name):
        self._name = name
        self.setToolTip(name)
        self._elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self._name, Qt.TextElideMode.ElideMiddle, self.width()))


class ResultActions(QFrame):
    """Keep access to completed files independent of the input queue and output settings."""

    def __init__(self):
        super().__init__()
        self.setObjectName("ClearFrame")
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 2, 0, 0)
        self.row.setSpacing(8)
        self.files = QComboBox()
        self.files.setAccessibleName(tr("Готовые файлы"))
        self.files.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.files.currentIndexChanged.connect(self._update_path)
        self.row.addWidget(self.files, 1)
        self.open_btn = command("Открыть", "open_file", lambda: self._open(False), role="SoftSmallButton")
        self.reveal_btn = command("В папке", "open_folder", lambda: self._open(True), role="SmallButton")
        self.row.addWidget(self.open_btn)
        self.row.addWidget(self.reveal_btn)
        self.hide()

    def clear(self):
        self.hide()
        self.files.clear()

    def add_file(self, path: str):
        if path:
            self.files.addItem(Path(path).name, path)
            self.files.setItemData(self.files.count() - 1, path, Qt.ItemDataRole.ToolTipRole)

    def finish(self, last_path: str):
        if last_path and self.files.findData(last_path) < 0:
            self.add_file(last_path)
        count = self.files.count()
        self.files.setCurrentIndex(count - 1)
        self.files.setVisible(count > 1)
        self.row.setAlignment(Qt.AlignmentFlag.AlignLeft if count < 2 else Qt.AlignmentFlag(0))
        self.setVisible(count > 0)

    def _update_path(self):
        path = self.files.currentData() or ""
        for widget in (self.files, self.open_btn, self.reveal_btn):
            widget.setToolTip(path)

    def selected_file(self) -> str:
        path = self.files.currentData() or ""
        if safe_is_file(path):
            return path
        show_toast("Файл не найден", path, kind="warning")
        return ""

    def _open(self, reveal: bool):
        path = self.selected_file()
        if path:
            ok = open_in_explorer(path, select_file=True) if reveal else open_file_default(path)
            if not ok:
                show_toast("Не удалось открыть папку" if reveal else "Не удалось открыть файл",
                           path, kind="warning")


class CaptureBar(QFrame):
    """Capture actions are immediate commands, not a persistent mode selection."""

    def __init__(self, capture, open_folder, settings, *, recording=False):
        super().__init__()
        self.setObjectName("ClearFrame")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.group = QFrame()
        self.group.setObjectName("WlSegmented")
        actions = QHBoxLayout(self.group)
        actions.setContentsMargins(3, 3, 3, 3)
        actions.setSpacing(2)
        self.area_title = "Записать область" if recording else "Выделить область"
        self.area = command(self.area_title, "record_area" if recording else "area",
                            lambda: capture("area"), role="CaptureAction", tip=self.area_title)
        self.full = command("Весь экран", "screen", lambda: capture("full"), role="CaptureAction")
        actions.addWidget(self.area)
        actions.addWidget(self.full)
        if not recording:
            self.all_screens = command("Все экраны", "screens", lambda: capture("all"),
                                       role="CaptureAction", tip="Захватить сразу все подключённые мониторы")
            actions.addWidget(self.all_screens)
        row.addWidget(self.group)
        self.hotkey = QLabel()
        self.hotkey.setObjectName("Keycap")
        row.addWidget(self.hotkey, alignment=Qt.AlignmentFlag.AlignVCenter)
        row.addStretch()
        self.folder = icon_action("Папка", "open_folder", open_folder)
        self.settings = icon_action("Настройки", "settings", settings)
        row.addWidget(self.folder)
        row.addWidget(self.settings)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        title = "Область" if self.width() < 650 else self.area_title
        self.area.setText("  " + tr(title))


class SourcePicker(QFrame):
    """Switch file sources without resetting the selection or the queue."""

    def __init__(self, drop_zone, library_title="Из библиотеки"):
        super().__init__()
        self.setObjectName("ClearFrame")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        self.header = QHBoxLayout()
        self.header.setSpacing(10)
        self.mode = SegmentedControl([("files", "С компьютера"), ("library", library_title)])
        self.mode.set_button_icon("files", "open_folder")
        self.mode.set_button_icon("library", "queue")
        self.header.addWidget(self.mode)
        self.header.addStretch()
        column.addLayout(self.header)
        self.drop_zone = drop_zone
        column.addWidget(drop_zone)
        self.library = QFrame()
        self.library.setObjectName("QuickSection")
        self.content_layout = QVBoxLayout(self.library)
        self.content_layout.setContentsMargins(12, 10, 12, 10)
        self.content_layout.setSpacing(6)
        column.addWidget(self.library)
        self.library.hide()
        self.mode.changed.connect(self._change_source)

    def make_refresh_button(self, service, refresh, title):
        """User-initiated refreshes must see external files even within the scan cache TTL."""
        def reload_files():
            if service is not None:
                service.invalidate_cache()
            refresh()

        self.mode.changed.connect(lambda key: reload_files() if key == "library" else None)
        return icon_action(title, "refresh", reload_files)

    def add_output_actions(self, open_folder, settings):
        folder = icon_action("Открыть папку", "open_folder", open_folder)
        gear = icon_action("Папка сохранения", "settings", settings)
        self.header.addWidget(folder)
        self.header.addWidget(gear)
        return folder, gear

    def _change_source(self, key):
        self.drop_zone.setVisible(key == "files")
        self.library.setVisible(key == "library")
