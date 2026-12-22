"""Shared Qt controls for capture and file-based tools."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from .i18n import tr
from .quick_controls import command
from .styles import SegmentedControl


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


class CaptureBar(QFrame):
    """Capture actions are immediate commands, not a persistent mode selection."""

    def __init__(self, capture, open_folder, settings, *, recording=False):
        super().__init__()
        self.setObjectName("QuickSection")
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 10, 10, 10)
        row.setSpacing(8)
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
