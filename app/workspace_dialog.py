"""First-run / Workspace Root setup dialog for WhiteKit unified category storage."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .config import (
    APP_NAME,
    APP_VERSION,
    WORKSPACE_SUBDIRS,
    AppSettings,
    get_default_workspace_root,
)
from .icons import SkeuoIconLabel
from .styles import (
    ToggleSwitch,
    apply_windows_titlebar_theme,
    get_app_stylesheet,
    get_theme,
    make_card,
    make_divider,
)


class WorkspaceSetupDialog(QDialog):
    """Clean modal dialog asking where WhiteKit should store categorized tool folders."""

    def __init__(
        self,
        settings: AppSettings,
        has_existing_overrides: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self._has_existing = has_existing_overrides
        self._titlebar_synced = False
        self.applied_workspace = False

        self.setWindowTitle(f"Рабочая папка — {APP_NAME} v{APP_VERSION}")
        self.setModal(True)
        self.setFixedWidth(560)
        self.setStyleSheet(get_app_stylesheet(self.settings.ui_theme, self.settings.ui_accent))

        self._build_ui()
        self._refresh_preview()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Header
        head = QHBoxLayout()
        head.setSpacing(11)
        mark = SkeuoIconLabel("brand", 44)
        head.addWidget(mark)

        title_v = QVBoxLayout()
        title_v.setSpacing(2)
        t_lbl = QLabel(f"Общая рабочая папка {APP_NAME}")
        t_lbl.setStyleSheet("font-size: 16.5px; font-weight: 700; background: transparent;")
        title_v.addWidget(t_lbl)

        ver_lbl = QLabel(f"Версия v{APP_VERSION} · Единое хранилище с синхронизацией инструментов")
        ver_lbl.setObjectName("MutedLabel")
        title_v.addWidget(ver_lbl)
        head.addLayout(title_v, stretch=1)
        root.addLayout(head)

        desc = QLabel(
            "Выберите базовую директорию для файлов PrismTools. Внутри автоматически зарезервируются "
            "подпапки по категориям, чтобы инструменты видели скачанные видео и аудио друг друга. "
            "Для любого инструмента вы всегда сможете указать отдельную папку в «Настройках»."
        )
        desc.setObjectName("MutedLabel")
        desc.setWordWrap(True)
        root.addWidget(desc)

        # Path picker row
        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.root_edit = QLineEdit(self.settings.workspace_root or get_default_workspace_root())
        self.root_edit.setPlaceholderText("Укажите базовую папку PrismTools...")
        self.root_edit.textChanged.connect(self._refresh_preview)
        dir_row.addWidget(self.root_edit, stretch=1)

        browse_btn = QPushButton("Обзор...")
        browse_btn.setObjectName("SoftButton")
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.clicked.connect(self._choose_dir)
        dir_row.addWidget(browse_btn)
        root.addLayout(dir_row)

        # Category structure preview card
        preview_card = make_card()
        pc = QVBoxLayout(preview_card)
        pc.setContentsMargins(14, 12, 14, 12)
        pc.setSpacing(7)

        pc_title = QLabel("Структура категорий по умолчанию:")
        pc_title.setObjectName("SectionTitle")
        pc.addWidget(pc_title)

        self._preview_labels: dict[str, QLabel] = {}
        rows = [
            ("shots", "shots", "Скриншоты"),
            ("rec", "record", "Записи и видео"),
            ("img", "images", "Изображения"),
            ("yt", "youtube", "Загрузчик"),
            ("mp3", "mp3", "Видео → MP3"),
            ("trim", "trim", "Нарезка аудио"),
        ]
        for key, icon_name, title in rows:
            r = QHBoxLayout()
            r.setSpacing(10)
            r.addWidget(SkeuoIconLabel(icon_name, 28))
            tag = QLabel(title)
            tag.setObjectName("SectionTitle")
            tag.setFixedWidth(116)
            r.addWidget(tag)

            path_lbl = QLabel("")
            path_lbl.setObjectName("MutedLabel")
            r.addWidget(path_lbl, stretch=1)
            self._preview_labels[key] = path_lbl
            pc.addLayout(r)

        root.addWidget(preview_card)

        # Option to switch all tools to unified workspace or keep existing custom paths
        opt_row = QHBoxLayout()
        opt_row.setSpacing(12)
        opt_v = QVBoxLayout()
        opt_v.setSpacing(2)
        opt_t = QLabel("Переключить все инструменты на эту папку")
        opt_t.setObjectName("SectionTitle")
        opt_v.addWidget(opt_t)
        opt_s = QLabel(
            "Если выключить — ваши ранее заданные папки останутся индивидуальными переопределениями."
            if self._has_existing
            else "Все 6 категорий по умолчанию будут сохранять файлы в свои подпапки выше."
        )
        opt_s.setObjectName("MutedLabel")
        opt_s.setWordWrap(True)
        opt_v.addWidget(opt_s)
        opt_row.addLayout(opt_v, stretch=1)

        self.reset_overrides_switch = ToggleSwitch(checked=True)
        opt_row.addWidget(self.reset_overrides_switch)
        root.addLayout(opt_row)

        root.addWidget(make_divider())

        # Footer buttons
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addStretch()

        skip_lbl = "Оставить текущие папки" if self._has_existing else "Настроить позже"
        self.skip_btn = QPushButton(skip_lbl)
        self.skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_btn.clicked.connect(self._on_skip)
        btns.addWidget(self.skip_btn)

        self.apply_btn = QPushButton("Применить и создать папки")
        self.apply_btn.setObjectName("PrimaryButton")
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(self._on_apply)
        btns.addWidget(self.apply_btn)
        root.addLayout(btns)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._titlebar_synced:
            self._titlebar_synced = True
            apply_windows_titlebar_theme(
                self, get_theme(self.settings.ui_theme, self.settings.ui_accent)["is_dark"]
            )

    def _choose_dir(self) -> None:
        start = self.root_edit.text().strip() or get_default_workspace_root()
        chosen = QFileDialog.getExistingDirectory(self, "Выберите общую рабочую папку PrismTools", start)
        if chosen:
            self.root_edit.setText(chosen)

    def _refresh_preview(self) -> None:
        base = Path(self.root_edit.text().strip() or get_default_workspace_root())
        for key, lbl in self._preview_labels.items():
            sub = WORKSPACE_SUBDIRS[key]
            full = str(base / sub)
            short = full if len(full) <= 46 else ("…" + full[-45:])
            lbl.setText(short)
            lbl.setToolTip(full)

    def _on_apply(self) -> None:
        chosen = self.root_edit.text().strip() or get_default_workspace_root()
        self.settings.apply_workspace_root(
            chosen,
            reset_overrides=self.reset_overrides_switch.isChecked(),
        )
        self.applied_workspace = True
        self.accept()

    def _on_skip(self) -> None:
        self.settings.workspace_configured = True
        self.applied_workspace = False
        self.reject()
