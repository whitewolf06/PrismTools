"""Shared shortcuts and compact Qt controls for the dashboard and mini-tray."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QGraphicsColorizeEffect, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QVBoxLayout,
)

from .config import AppSettings
from .hotkeys import get_hotkey_label
from .i18n import tr
from .icons import SkeuoIconLabel, bind_icon

# action, module, preference, description
SHORTCUTS = (
    ("area", "shots", "shot_hotkey_area", "Снимок области"),
    ("full", "shots", "shot_hotkey_full", "Весь экран"),
    ("rec", "video", "rec_hotkey", "Запись области"),
    ("picker", "pipette", "picker_hotkey", "Пипетка"),
)

# Directory identifiers deliberately differ from optional module identifiers.
FOLDERS = (
    ("shots", "shots", "Скриншоты"),
    ("rec", "video", "Записи"),
    ("img", "images", "Изображения"),
    ("yt", "yt", "Загрузки"),
    ("mp3", "mp3", "MP3"),
    ("trim", "trim", "Фрагменты"),
)


def label(text, role=""):
    obj = QLabel(text)
    obj.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    obj.setTextFormat(Qt.TextFormat.PlainText)
    obj.setObjectName(role)
    obj.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return obj


def command(text, icon, callback, *, role="QuickButton", size=18, variant="action", tip=""):
    button = QPushButton(("  " + text) if text else "")
    button.setObjectName(role)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setAccessibleName(tr(text or tip))
    if tip:
        button.setToolTip(tip)
    if icon:
        bind_icon(button, icon, size, variant)
    button.clicked.connect(callback)
    return button


def section(title, *, pad=12, spacing=6):
    frame = QFrame()
    frame.setObjectName("QuickSection")
    column = QVBoxLayout(frame)
    column.setContentsMargins(pad, pad, pad, pad)
    column.setSpacing(spacing)
    head = QHBoxLayout()
    head.setSpacing(6)
    head.addWidget(label(title, "QuickSectionTitle"))
    head.addStretch()
    column.addLayout(head)
    return frame, column, head


class RowButton(QPushButton):
    """Native clickable row with keyboard support and a custom child layout."""

    def __init__(self, title, *, margins=(6, 4, 6, 4), spacing=8, role="QuickRow"):
        super().__init__()
        self.setObjectName(role)
        self.setAccessibleName(tr(title))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.line = QHBoxLayout(self)
        self.line.setContentsMargins(*margins)
        self.line.setSpacing(spacing)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def sizeHint(self):
        return self.line.sizeHint()

    def minimumSizeHint(self):
        return self.line.minimumSize()


class FolderButton(RowButton):
    """Keep the original PNG. Only the icon is desaturated while the row is idle."""

    def __init__(self, category, title, *, compact=False):
        super().__init__(title, margins=(4, 2, 4, 2), spacing=6, role='FolderRow')
        self.category = category
        self.image = SkeuoIconLabel("folder_" + category, 22 if compact else 24)
        self.image.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.effect = QGraphicsColorizeEffect(self.image)
        self.effect.setColor(QColor("#929ba7"))
        self.effect.setStrength(0.70)
        self.image.setGraphicsEffect(self.effect)
        self.line.addWidget(self.image)
        if not compact:
            self.line.addWidget(label(title, "FolderName"))
            self.line.addStretch()
        self.setFixedHeight(32)
        self.title = tr(title)

    def refresh_path(self, settings: AppSettings):
        tip = self.title + "\n" + settings.get_category_dir(self.category)
        if getattr(settings, self.category + "_output_mode", "") == "source":
            tip += "\n" + tr("Новые файлы сохраняются рядом с исходными.")
        self.setToolTip(tip)

    def enterEvent(self, event):
        self.effect.setEnabled(False)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.effect.setEnabled(True)
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.effect.setEnabled(False)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.effect.setEnabled(not self.underMouse())
        super().focusOutEvent(event)


def set_keycap(cap, preset, error=""):
    text = get_hotkey_label(preset)
    cap.setText(('!  ' if text and error else '') + text if text else 'Откл.')
    cap.setToolTip(error or text)
    cap.setObjectName("KeyConflict" if text and error else "Keycap")
    cap.style().unpolish(cap)
    cap.style().polish(cap)
    cap.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
