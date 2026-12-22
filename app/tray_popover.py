"""ShiftApp-inspired floating Mini Tray Popover for WhiteKit (quick capture + hotkey hints, no CPU/RAM)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .config import APP_NAME, AppSettings
from .hotkeys import get_hotkey_label
from .icons import SkeuoIconLabel, bind_icon, get_icon
from .styles import get_theme, load_legato_fonts


class _PopoverActionRow(QFrame):
    """Clickable ShiftApp-style menu row with leading icon, label, optional meta, and trailing glyph."""

    clicked = Signal()

    def __init__(
        self,
        icon_name: str,
        title: str,
        trailing: str = "›",
        danger: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._danger = danger
        self.setObjectName("TrayRowDanger" if danger else "TrayRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 7, 10, 7)
        lay.setSpacing(10)

        self.icon_lbl = SkeuoIconLabel(icon_name, 28)
        lay.addWidget(self.icon_lbl)

        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("TrayRowTitleDanger" if danger else "TrayRowTitle")
        lay.addWidget(self.title_lbl, stretch=1)

        self.meta_lbl = QLabel("", self)
        self.meta_lbl.setObjectName("TrayRowMeta")
        lay.addWidget(self.meta_lbl)
        self.meta_lbl.setVisible(False)

        self.trail_lbl = QLabel(trailing, self)
        self.trail_lbl.setObjectName("TrayRowTrail")
        lay.addWidget(self.trail_lbl)
        self.trail_lbl.setVisible(bool(trailing))

    def set_meta(self, text: str) -> None:
        self.meta_lbl.setText(text)
        self.meta_lbl.setVisible(bool(text))

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.setProperty("disabledState", not enabled)
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            self.isEnabled()
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _OpenAppHeroButton(QFrame):
    """Prominent accented CTA card in the mini tray that clearly opens the full PrismTools window."""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("TrayOpenAppBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Развернуть главное окно {APP_NAME} со всеми инструментами")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(11, 9, 11, 9)
        lay.setSpacing(10)

        self.icon_lbl = SkeuoIconLabel("brand", 30)
        lay.addWidget(self.icon_lbl)

        txt_v = QVBoxLayout()
        txt_v.setContentsMargins(0, 0, 0, 0)
        txt_v.setSpacing(1)

        self.title_lbl = QLabel(f"Открыть {APP_NAME}")
        self.title_lbl.setObjectName("TrayOpenAppTitle")
        txt_v.addWidget(self.title_lbl)

        self.sub_lbl = QLabel("Все инструменты, библиотека и настройки")
        self.sub_lbl.setObjectName("TrayOpenAppSub")
        txt_v.addWidget(self.sub_lbl)
        lay.addLayout(txt_v, stretch=1)

        self.arrow_badge = QLabel("↗")
        self.arrow_badge.setObjectName("TrayOpenAppArrow")
        self.arrow_badge.setFixedSize(26, 26)
        self.arrow_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.arrow_badge)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            self.isEnabled()
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class TrayPopoverWidget(QWidget):
    """Floating mini-tray popover card (ShiftApp vibe) without CPU/RAM telemetry."""

    capture_requested = Signal(str)  # "area" | "full"
    record_area_requested = Signal()
    pick_color_requested = Signal()
    open_main_requested = Signal()
    open_settings_requested = Signal()
    edit_last_requested = Signal()
    youtube_from_clipboard_requested = Signal()
    open_shots_folder_requested = Signal()
    open_folder_requested = Signal(str)  # "workspace" | "shots" | "rec" | "yt" | "mp3"
    quit_requested = Signal()

    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._theme_name = settings.ui_theme
        self._accent_name = settings.ui_accent
        self._auto_hide_enabled = True

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._build_ui()
        self.apply_theme(self._theme_name, self._accent_name)
        self.refresh_info()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)

        self.card = QFrame()
        self.card.setObjectName("TrayCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 110))
        self.card.setGraphicsEffect(shadow)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(14, 13, 14, 11)
        lay.setSpacing(10)

        # 1. Header: Brand mark + WhiteKit + Settings + Close
        head = QHBoxLayout()
        head.setSpacing(9)

        self.brand_mark = SkeuoIconLabel("brand", 34)
        head.addWidget(self.brand_mark)

        title = QLabel(APP_NAME)
        title.setObjectName("TrayBrand")
        head.addWidget(title)

        head.addStretch()

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("TrayIconBtn")
        self.settings_btn.setFixedSize(32, 32)
        bind_icon(self.settings_btn, "settings", 24)
        self.settings_btn.setToolTip(f"Настройки {APP_NAME}")
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(self._on_open_settings)
        head.addWidget(self.settings_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("TrayIconBtn")
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setToolTip("Свернуть")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide)
        head.addWidget(self.close_btn)
        lay.addLayout(head)

        # 2. ShiftApp-style 2-button segmented quick-capture bar
        self.mode_box = QFrame()
        self.mode_box.setObjectName("TrayModeBox")
        mb = QHBoxLayout(self.mode_box)
        mb.setContentsMargins(4, 4, 4, 4)
        mb.setSpacing(4)

        self.area_btn = QPushButton(" Область")
        self.area_btn.setObjectName("TrayModePrimary")
        bind_icon(self.area_btn, "area", 24)
        self.area_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.area_btn.clicked.connect(lambda: self._emit_capture("area"))
        mb.addWidget(self.area_btn, stretch=1)

        self.full_btn = QPushButton(" Экран")
        self.full_btn.setObjectName("TrayModeSecondary")
        bind_icon(self.full_btn, "screen", 24)
        self.full_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.full_btn.clicked.connect(lambda: self._emit_capture("full"))
        mb.addWidget(self.full_btn, stretch=1)
        lay.addWidget(self.mode_box)

        # 3. Compact status line (live dot + ready / last shot info)
        st_row = QHBoxLayout()
        st_row.setContentsMargins(2, 0, 2, 0)
        st_row.setSpacing(7)

        self.dot_lbl = QLabel("●")
        self.dot_lbl.setObjectName("TrayDot")
        st_row.addWidget(self.dot_lbl)

        self.status_lbl = QLabel("Готов к работе")
        self.status_lbl.setObjectName("TrayStatusText")
        st_row.addWidget(self.status_lbl, stretch=1)
        lay.addLayout(st_row)

        # 4. Main global hotkeys cheatsheet box (compact, clean, no CPU/RAM)
        self.hk_box = QFrame()
        self.hk_box.setObjectName("TrayHotkeyBox")
        hk_v = QVBoxLayout(self.hk_box)
        hk_v.setContentsMargins(10, 8, 10, 8)
        hk_v.setSpacing(6)

        hk_head = QLabel("ГОРЯЧИЕ КЛАВИШИ")
        hk_head.setObjectName("TraySubHeader")
        hk_v.addWidget(hk_head)

        self._hk_row_area = QWidget()
        self._hk_row_area.setStyleSheet("background: transparent;")
        r1 = QHBoxLayout(self._hk_row_area)
        r1.setContentsMargins(0, 0, 0, 0)
        r1.setSpacing(8)
        l1 = QLabel("Скриншот области")
        l1.setObjectName("TrayHkLabel")
        r1.addWidget(l1)
        r1.addStretch()
        self.area_hk_pill = QLabel("Alt + Shift + S")
        self.area_hk_pill.setObjectName("TrayKbd")
        r1.addWidget(self.area_hk_pill)
        hk_v.addWidget(self._hk_row_area)

        self._hk_row_full = QWidget()
        self._hk_row_full.setStyleSheet("background: transparent;")
        r2 = QHBoxLayout(self._hk_row_full)
        r2.setContentsMargins(0, 0, 0, 0)
        r2.setSpacing(8)
        l2 = QLabel("Весь экран")
        l2.setObjectName("TrayHkLabel")
        r2.addWidget(l2)
        r2.addStretch()
        self.full_hk_pill = QLabel("Alt + Shift + F")
        self.full_hk_pill.setObjectName("TrayKbd")
        r2.addWidget(self.full_hk_pill)
        hk_v.addWidget(self._hk_row_full)

        self._hk_row_rec = QWidget()
        self._hk_row_rec.setStyleSheet("background: transparent;")
        r3 = QHBoxLayout(self._hk_row_rec)
        r3.setContentsMargins(0, 0, 0, 0)
        r3.setSpacing(8)
        l3 = QLabel("Запись области")
        l3.setObjectName("TrayHkLabel")
        r3.addWidget(l3)
        r3.addStretch()
        self.rec_hk_pill = QLabel("Alt + Shift + R")
        self.rec_hk_pill.setObjectName("TrayKbd")
        r3.addWidget(self.rec_hk_pill)
        hk_v.addWidget(self._hk_row_rec)

        self._hk_row_pick = QWidget()
        self._hk_row_pick.setStyleSheet("background: transparent;")
        r4 = QHBoxLayout(self._hk_row_pick)
        r4.setContentsMargins(0, 0, 0, 0)
        r4.setSpacing(8)
        l4 = QLabel("Пипетка цвета")
        l4.setObjectName("TrayHkLabel")
        r4.addWidget(l4)
        r4.addStretch()
        self.pick_hk_pill = QLabel("Alt + Shift + C")
        self.pick_hk_pill.setObjectName("TrayKbd")
        r4.addWidget(self.pick_hk_pill)
        hk_v.addWidget(self._hk_row_pick)

        lay.addWidget(self.hk_box)

        # 5. Prominent Open-App Hero CTA (clearly separated BEFORE the quick tools list)
        self.open_app_btn = _OpenAppHeroButton()
        self.open_app_btn.clicked.connect(self._on_open_main)
        lay.addWidget(self.open_app_btn)

        # 6. Divider + Quick Tools section
        div1 = QFrame()
        div1.setObjectName("TrayDivider")
        div1.setFixedHeight(1)
        lay.addWidget(div1)

        tools_hdr = QLabel("БЫСТРЫЕ ИНСТРУМЕНТЫ")
        tools_hdr.setObjectName("TraySubHeader")
        tools_hdr.setContentsMargins(4, 0, 0, 0)
        lay.addWidget(tools_hdr)

        links_v = QVBoxLayout()
        links_v.setSpacing(2)

        self.rec_row = _PopoverActionRow("record", "Записать область (MP4 / GIF)", trailing="›")
        self.rec_row.clicked.connect(self._on_record_area)
        links_v.addWidget(self.rec_row)

        self.picker_row = _PopoverActionRow("pipette", "Пипетка цвета (лупа)", trailing="›")
        self.picker_row.clicked.connect(self._on_pick_color)
        links_v.addWidget(self.picker_row)

        self.edit_last_row = _PopoverActionRow("edit", "Редактировать последний скрин", trailing="›")
        self.edit_last_row.clicked.connect(self._on_edit_last)
        links_v.addWidget(self.edit_last_row)

        self.yt_clip_row = _PopoverActionRow("youtube", "Скачать по ссылке из буфера", trailing="›")
        self.yt_clip_row.clicked.connect(self._on_yt_clipboard)
        links_v.addWidget(self.yt_clip_row)

        self.folder_row = _PopoverActionRow("folder", f"Папка {APP_NAME}", trailing="›")
        self.folder_row.clicked.connect(lambda: self._on_open_folder("workspace"))
        links_v.addWidget(self.folder_row)

        # Quick-access category folder chips right under the main app folder
        chips_wrap = QWidget()
        chips_wrap.setObjectName("TraySubWrap")
        cw = QHBoxLayout(chips_wrap)
        cw.setContentsMargins(38, 2, 6, 4)
        cw.setSpacing(5)

        self._folder_chips: dict[str, QPushButton] = {}
        for cat_key, cat_label in (
            ("shots", "Скриншоты"),
            ("rec", "Записи"),
            ("yt", "Загрузки"),
            ("mp3", "MP3"),
        ):
            btn = QPushButton(cat_label)
            btn.setObjectName("TrayFolderChip")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=cat_key: self._on_open_folder(k))
            cw.addWidget(btn)
            self._folder_chips[cat_key] = btn
        cw.addStretch()
        links_v.addWidget(chips_wrap)

        lay.addLayout(links_v)

        # 6. Divider + quit row
        div2 = QFrame()
        div2.setObjectName("TrayDivider")
        div2.setFixedHeight(1)
        lay.addWidget(div2)

        self.quit_row = _PopoverActionRow("power", f"Выйти из {APP_NAME}", trailing="", danger=True)
        self.quit_row.clicked.connect(self._on_quit)
        lay.addWidget(self.quit_row)

        outer.addWidget(self.card)
        self.setFixedWidth(382)

    def apply_enabled_modules(self) -> None:
        shots_on = self.settings.is_module_enabled("shots")
        video_on = self.settings.is_module_enabled("video")
        pick_on = self.settings.is_module_enabled("pipette")
        yt_on = self.settings.is_module_enabled("yt")
        mp3_on = self.settings.is_module_enabled("mp3")

        self.mode_box.setVisible(shots_on)
        self._hk_row_area.setVisible(shots_on)
        self._hk_row_full.setVisible(shots_on)
        self._hk_row_rec.setVisible(video_on)
        self._hk_row_pick.setVisible(pick_on)
        self.hk_box.setVisible(shots_on or video_on or pick_on)

        self.rec_row.setVisible(video_on)
        self.picker_row.setVisible(pick_on)
        self.edit_last_row.setVisible(shots_on)
        self.yt_clip_row.setVisible(yt_on)

        if "shots" in self._folder_chips:
            self._folder_chips["shots"].setVisible(shots_on)
        if "rec" in self._folder_chips:
            self._folder_chips["rec"].setVisible(video_on)
        if "yt" in self._folder_chips:
            self._folder_chips["yt"].setVisible(yt_on)
        if "mp3" in self._folder_chips:
            self._folder_chips["mp3"].setVisible(mp3_on)
        self.adjustSize()

    def apply_theme(self, theme_name: str, accent_name: str) -> None:
        self._theme_name = theme_name
        self._accent_name = accent_name
        self.brand_mark.refresh(theme_name, accent_name)
        self.open_app_btn.icon_lbl.refresh(theme_name, accent_name)
        self.area_btn.setIcon(get_icon("area", 24, theme_name, accent_name))
        self.full_btn.setIcon(get_icon("screen", 24, theme_name, accent_name))
        self.rec_row.icon_lbl.refresh(theme_name, accent_name)
        self.picker_row.icon_lbl.refresh(theme_name, accent_name)
        self.edit_last_row.icon_lbl.refresh(theme_name, accent_name)
        self.yt_clip_row.icon_lbl.refresh(theme_name, accent_name)
        self.folder_row.icon_lbl.refresh(theme_name, accent_name)
        self.quit_row.icon_lbl.refresh(theme_name, accent_name)
        t = get_theme(theme_name, accent_name)
        font = load_legato_fonts()

        self.setStyleSheet(
            f"""
            QWidget {{
                font-family: "{font}", "Segoe UI", Arial, sans-serif;
            }}
            QFrame#TrayCard {{
                background-color: {t["sidebar_bg"]};
                border: 1px solid {t["border_2"]};
                border-radius: 14px;
            }}
            QLabel#TrayBrand {{
                color: {t["text"]};
                font-size: 15px;
                font-weight: 700;
                background: transparent;
            }}
            QPushButton#TrayIconBtn {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 8px;
                color: {t["text_2"]};
                font-size: 13px;
                padding: 0px;
                min-height: 0px;
            }}
            QPushButton#TrayIconBtn:hover {{
                background: {t["bg_soft"]};
                border-color: {t["border"]};
                color: {t["text"]};
            }}
            QFrame#TrayModeBox {{
                background-color: {t["input_bg"]};
                border: 1px solid {t["border"]};
                border-radius: 10px;
            }}
            QPushButton#TrayModePrimary {{
                background-color: {t["accent_soft"]};
                border: 1px solid {t["accent_border"]};
                border-radius: 7px;
                color: {t["accent"]};
                font-size: 13px;
                font-weight: 600;
                padding: 7px 10px;
                min-height: 22px;
            }}
            QPushButton#TrayModePrimary:hover {{
                background-color: {t["accent_soft_hover"]};
                border: 1px solid {t["accent_border_hover"]};
            }}
            QPushButton#TrayModeSecondary {{
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 7px;
                color: {t["text_2"]};
                font-size: 13px;
                font-weight: 500;
                padding: 7px 10px;
                min-height: 22px;
            }}
            QPushButton#TrayModeSecondary:hover {{
                background-color: {t["bg_soft"]};
                border: 1px solid {t["border"]};
                color: {t["text"]};
            }}
            QLabel#TrayDot {{
                color: {t["success"]};
                font-size: 10px;
                background: transparent;
            }}
            QLabel#TrayStatusText {{
                color: {t["text_2"]};
                font-size: 12px;
                background: transparent;
            }}
            QFrame#TrayHotkeyBox {{
                background-color: {t["bg_raised"]};
                border: 1px solid {t["border"]};
                border-radius: 9px;
            }}
            QLabel#TraySubHeader {{
                color: {t["text_3"]};
                font-size: 10px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#TrayHkLabel {{
                color: {t["text_2"]};
                font-size: 12px;
                background: transparent;
            }}
            QLabel#TrayKbd {{
                background-color: {t["input_bg"]};
                color: {t["text"]};
                border: 1px solid {t["border_2"]};
                border-radius: 5px;
                padding: 2px 7px;
                font-family: "Cascadia Mono", Consolas, monospace;
                font-size: 11px;
            }}
            QFrame#TrayDivider {{
                background-color: {t["border"]};
                border: none;
            }}
            QFrame#TrayOpenAppBtn {{
                background-color: {t["accent_soft"]};
                border: 1px solid {t["accent_border"]};
                border-radius: 10px;
            }}
            QFrame#TrayOpenAppBtn:hover {{
                background-color: {t["accent_soft_hover"]};
                border: 1px solid {t["accent_border_hover"]};
            }}
            QLabel#TrayOpenAppTitle {{
                color: {t["text"]};
                font-size: 13.5px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#TrayOpenAppSub {{
                color: {t["text_2"]};
                font-size: 11px;
                font-weight: 500;
                background: transparent;
            }}
            QLabel#TrayOpenAppArrow {{
                background-color: {t["accent"]};
                color: {t["on_accent"]};
                border-radius: 7px;
                font-size: 14px;
                font-weight: 700;
            }}
            QFrame#TrayRow, QFrame#TrayRowDanger {{
                background-color: transparent;
                border-radius: 8px;
            }}
            QFrame#TrayRow:hover {{
                background-color: {t["bg_soft"]};
            }}
            QFrame#TrayRowDanger:hover {{
                background-color: {t["danger_soft"]};
            }}
            QFrame#TrayRow[disabledState="true"]:hover {{
                background-color: transparent;
            }}
            QLabel#TrayRowIcon, QLabel#TrayRowTitle {{
                color: {t["text"]};
                font-size: 13px;
                font-weight: 500;
                background: transparent;
            }}
            QFrame#TrayRow[disabledState="true"] QLabel {{
                color: {t["text_3"]};
            }}
            QLabel#TrayRowIconDanger, QLabel#TrayRowTitleDanger {{
                color: {t["text_2"]};
                font-size: 13px;
                font-weight: 500;
                background: transparent;
            }}
            QFrame#TrayRowDanger:hover QLabel#TrayRowIconDanger,
            QFrame#TrayRowDanger:hover QLabel#TrayRowTitleDanger {{
                color: {t["err_text"]};
            }}
            QLabel#TrayRowMeta {{
                color: {t["text_3"]};
                font-size: 11.5px;
                background: transparent;
            }}
            QLabel#TrayRowTrail {{
                color: {t["text_3"]};
                font-size: 14px;
                background: transparent;
            }}
            QWidget#TraySubWrap {{
                background: transparent;
            }}
            QPushButton#TrayFolderChip {{
                background-color: {t["bg_soft"]};
                color: {t["text_2"]};
                border: 1px solid {t["border"]};
                border-radius: 6px;
                padding: 3px 8px;
                font-size: 11px;
                font-weight: 500;
            }}
            QPushButton#TrayFolderChip:hover {{
                background-color: {t["accent_soft"]};
                color: {t["accent"]};
                border-color: {t["accent_border"]};
            }}
            """
        )

    def refresh_info(
        self,
        last_shot_summary: str = "",
        has_last_shot: bool = False,
        shots_count: int = 0,
    ) -> None:
        screens_n = len(QGuiApplication.screens())
        if last_shot_summary:
            self.status_lbl.setText(last_shot_summary)
        else:
            mon_word = "монитор" if screens_n == 1 else ("монитора" if 2 <= screens_n <= 4 else "мониторов")
            self.status_lbl.setText(f"Готов к работе · {screens_n} {mon_word}")

        area_hk = get_hotkey_label(self.settings.shot_hotkey_area) or "Откл."
        full_hk = get_hotkey_label(self.settings.shot_hotkey_full) or "Откл."
        rec_hk = get_hotkey_label(self.settings.rec_hotkey) or "Откл."
        pick_hk = get_hotkey_label(self.settings.picker_hotkey) or "Откл."
        self.area_hk_pill.setText(area_hk)
        self.full_hk_pill.setText(full_hk)
        self.rec_hk_pill.setText(rec_hk)
        self.pick_hk_pill.setText(pick_hk)

        self.edit_last_row.setEnabled(has_last_shot)
        self.edit_last_row.set_meta("" if has_last_shot else "Нет")

        ws_root = self.settings.get_workspace_root()
        ws_name = Path(ws_root).name or ws_root
        if len(ws_name) > 18:
            ws_name = ws_name[:16] + "…"
        self.folder_row.set_meta(ws_name)
        self.folder_row.setToolTip(f"Общая рабочая папка: {ws_root}")

        chip_titles = {
            "shots": "Скриншоты",
            "rec": "Записи",
            "yt": "Загрузки",
            "mp3": "MP3",
        }
        for cat_key, btn in self._folder_chips.items():
            resolved = self.settings.get_category_dir(cat_key)
            btn.setToolTip(f"{chip_titles.get(cat_key, cat_key)}: {resolved}")
        shots_chip = self._folder_chips.get("shots")
        if shots_chip is not None:
            shots_chip.setText(f"Скриншоты ({shots_count})" if shots_count > 0 else "Скриншоты")

    def show_near_tray(self) -> None:
        """Show popover anchored neatly above the bottom-right Windows taskbar."""
        self.adjustSize()
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            margin = 8
            # Anchor right side above system tray, keeping inside visible screen bounds
            x = avail.right() - self.width() - margin + 12
            y = avail.bottom() - self.height() - margin + 12
            self.move(max(avail.left(), x), max(avail.top(), y))
        self.show()
        self.raise_()
        self.activateWindow()

    def set_auto_hide_enabled(self, enabled: bool) -> None:
        self._auto_hide_enabled = enabled

    def changeEvent(self, event: QEvent) -> None:
        if (
            self._auto_hide_enabled
            and event.type() == QEvent.Type.ActivationChange
            and not self.isActiveWindow()
            and self.isVisible()
        ):
            self.hide()
        super().changeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def _emit_capture(self, mode: str) -> None:
        self.hide()
        self.capture_requested.emit(mode)

    def _on_record_area(self) -> None:
        self.hide()
        self.record_area_requested.emit()

    def _on_pick_color(self) -> None:
        self.hide()
        self.pick_color_requested.emit()

    def _on_open_main(self) -> None:
        self.hide()
        self.open_main_requested.emit()

    def _on_open_settings(self) -> None:
        self.hide()
        self.open_settings_requested.emit()

    def _on_edit_last(self) -> None:
        self.hide()
        self.edit_last_requested.emit()

    def _on_yt_clipboard(self) -> None:
        self.hide()
        self.youtube_from_clipboard_requested.emit()

    def _on_open_folder(self, category: str = "workspace") -> None:
        self.hide()
        if category == "shots":
            self.open_shots_folder_requested.emit()
        self.open_folder_requested.emit(category)

    def _on_quit(self) -> None:
        self.hide()
        self.quit_requested.emit()
