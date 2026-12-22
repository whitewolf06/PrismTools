"""Interactive Modules customization dialog: toggle individual tools + 1-click presets."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import APP_NAME, OPTIONAL_MODULES, AppSettings, save_settings
from .icons import SkeuoIconLabel
from .styles import FlowLayout, ToggleSwitch, apply_windows_titlebar_theme, get_app_stylesheet, get_theme, make_card

MODULE_PRESETS: list[tuple[str, str, set[str]]] = [
    (
        "all",
        "Всё включено",
        {m[0] for m in OPTIONAL_MODULES},
    ),
    (
        "capture",
        "Только экран",
        {"shots", "video", "pipette"},
    ),
    (
        "no_dev",
        "Без Dev-кармана",
        {m[0] for m in OPTIONAL_MODULES if m[0] != "dev"},
    ),
]


class ModulesDialog(QDialog):
    """Lets users hide unused modules from sidebar, Overview, Mini Tray, and release their hotkeys."""

    modules_changed = Signal()

    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._switches: dict[str, ToggleSwitch] = {}
        self._loading = False
        self._titlebar_synced = False

        self.setWindowTitle(f"Модули — {APP_NAME}")
        self.setMinimumSize(520, 480)
        self.resize(560, 560)
        self.setStyleSheet(get_app_stylesheet(self.settings.ui_theme, self.settings.ui_accent))
        self._build_ui()
        self._sync_switches()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._titlebar_synced:
            self._titlebar_synced = True
            apply_windows_titlebar_theme(
                self, get_theme(self.settings.ui_theme, self.settings.ui_accent)["is_dark"]
            )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title = QLabel("Модули и инструменты")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        sub = QLabel(
            "Скрытые инструменты исчезают из меню, «Быстрого старта» и мини-трея, а их глобальные горячие клавиши освобождаются. "
            "Вернуть любой модуль можно в любой момент."
        )
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        root.addWidget(sub)

        # Quick presets row
        presets_row = FlowLayout(h_spacing=8, v_spacing=6)
        for _pid, label, enabled_set in MODULE_PRESETS:
            btn = QPushButton(label)
            btn.setObjectName("SoftSmallButton" if _pid == "all" else "SmallButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, s=enabled_set: self._apply_preset(s))
            presets_row.addWidget(btn)
        root.addLayout(presets_row)

        # Scrollable module toggles card
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        card = make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 10, 14, 10)
        cl.setSpacing(8)

        for idx, (key, icon_name, label, desc) in enumerate(OPTIONAL_MODULES):
            if idx > 0:
                div = QFrame()
                div.setObjectName("Divider")
                div.setFixedHeight(1)
                cl.addWidget(div)

            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 4, 0, 4)
            rl.setSpacing(10)

            rl.addWidget(SkeuoIconLabel(icon_name, 30))

            tv = QVBoxLayout()
            tv.setContentsMargins(0, 0, 0, 0)
            tv.setSpacing(1)
            tl = QLabel(label)
            tl.setObjectName("SectionTitle")
            tv.addWidget(tl)
            dl = QLabel(desc)
            dl.setObjectName("MutedLabel")
            dl.setWordWrap(True)
            tv.addWidget(dl)
            rl.addLayout(tv, stretch=1)

            sw = ToggleSwitch()
            sw.toggled.connect(lambda checked, k=key: self._on_toggled(k, checked))
            rl.addWidget(sw, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._switches[key] = sw
            cl.addWidget(row)

        scroll.setWidget(card)
        root.addWidget(scroll, stretch=1)

        footer = QHBoxLayout()
        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("MutedLabel")
        footer.addWidget(self.count_lbl)
        footer.addStretch()

        done_btn = QPushButton("Готово")
        done_btn.setObjectName("PrimaryButton")
        done_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        done_btn.clicked.connect(self.accept)
        footer.addWidget(done_btn)
        root.addLayout(footer)

    def _sync_switches(self) -> None:
        self._loading = True
        try:
            enabled_count = 0
            for key, sw in self._switches.items():
                en = self.settings.is_module_enabled(key)
                if en:
                    enabled_count += 1
                sw.setChecked(en)
            total = len(self._switches)
            self.count_lbl.setText(f"Активно модулей: {enabled_count} из {total}")
        finally:
            self._loading = False

    def _on_toggled(self, key: str, checked: bool) -> None:
        if self._loading:
            return
        self.settings.set_module_enabled(key, checked)
        save_settings(self.settings)
        self._sync_switches()
        self.modules_changed.emit()

    def _apply_preset(self, enabled_keys: set[str]) -> None:
        self.settings.set_enabled_modules(enabled_keys)
        save_settings(self.settings)
        self._sync_switches()
        self.modules_changed.emit()
