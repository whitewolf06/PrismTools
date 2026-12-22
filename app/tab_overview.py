"""Home 'Обзор' dashboard inspired by ShiftApp + WhiteVPN + Fono (silk hero, quick modules, activity)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import WORKSPACE_SUBDIRS, AppSettings
from .hotkeys import get_hotkey_label
from .icons import SkeuoIconLabel, bind_icon, get_icon
from .media_library import MediaLibraryService
from .styles import FlowLayout, SilkHeroBanner, TactileCard, get_theme, make_card, make_divider


@dataclass
class ActivityEntry:
    icon: str
    title: str
    tool_label: str
    meta: str
    timestamp: str
    callback: Optional[Callable[[], None]] = None


class _ModuleQuickCard(TactileCard):
    """Clickable ShiftApp/WhiteVPN quick-launch tool card with smooth QPainter 3D bevel."""

    clicked = Signal()

    def __init__(
        self,
        icon_name: str,
        title: str,
        desc: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(interactive=True, radius=13.0, parent=parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(15, 14, 15, 14)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(12)

        self.icon_box = SkeuoIconLabel(icon_name, 58)
        top.addWidget(self.icon_box, alignment=Qt.AlignmentFlag.AlignVCenter)

        title_v = QVBoxLayout()
        title_v.setSpacing(2)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("DropTitle")
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setMinimumWidth(0)
        title_v.addWidget(self.title_lbl)

        self.badge_lbl = QLabel("")
        self.badge_lbl.setObjectName("TagNeutral")
        title_v.addWidget(self.badge_lbl, alignment=Qt.AlignmentFlag.AlignLeft)
        top.addLayout(title_v, stretch=1)

        arrow = QLabel("›")
        arrow.setObjectName("MutedLabel")
        arrow.setStyleSheet("font-size: 18px; background: transparent;")
        top.addWidget(arrow, alignment=Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        self.desc_lbl = QLabel(desc)
        self.desc_lbl.setObjectName("MutedLabel")
        self.desc_lbl.setWordWrap(True)
        lay.addWidget(self.desc_lbl)

        self.meta_lbl = QLabel("")
        self.meta_lbl.setObjectName("TagOk")
        lay.addWidget(self.meta_lbl, alignment=Qt.AlignmentFlag.AlignLeft)

    def set_badges(self, primary_tag: str, meta_tag: str, ok_style: bool = True) -> None:
        self.badge_lbl.setText(primary_tag)
        self.badge_lbl.setVisible(bool(primary_tag))
        self.badge_lbl.adjustSize()
        self.meta_lbl.setText(meta_tag)
        self.meta_lbl.setObjectName("TagOk" if ok_style else "TagNeutral")
        self.meta_lbl.style().unpolish(self.meta_lbl)
        self.meta_lbl.style().polish(self.meta_lbl)
        self.meta_lbl.setVisible(bool(meta_tag))
        self.meta_lbl.adjustSize()

    def set_icon_theme(self, theme_name: str, accent_name: str) -> None:
        self.icon_box.refresh(theme_name, accent_name)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _ActivityRow(QFrame):
    """Clickable recent activity row."""

    clicked = Signal()

    def __init__(self, entry: ActivityEntry, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._has_cb = entry.callback is not None
        self.setObjectName("InteractiveCard" if self._has_cb else "Card")
        if self._has_cb:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)

        icon_map = {"✂": "shots", "▶": "youtube", "♫": "mp3", "〰": "trim"}
        icon_key = icon_map.get(entry.icon, entry.icon)
        ic = SkeuoIconLabel(icon_key, 28)
        lay.addWidget(ic)

        title_lbl = QLabel(entry.title)
        title_lbl.setObjectName("SectionTitle")
        lay.addWidget(title_lbl, stretch=1)

        tool_pill = QLabel(entry.tool_label)
        tool_pill.setObjectName("TagNeutral")
        lay.addWidget(tool_pill)

        if entry.meta:
            meta_lbl = QLabel(entry.meta)
            meta_lbl.setObjectName("MutedLabel")
            lay.addWidget(meta_lbl)

        ts_lbl = QLabel(entry.timestamp)
        ts_lbl.setObjectName("MutedLabel")
        lay.addWidget(ts_lbl)

        if self._has_cb:
            chev = QLabel("›")
            chev.setObjectName("MutedLabel")
            chev.setStyleSheet("font-size: 15px; background: transparent;")
            lay.addWidget(chev)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            self._has_cb
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class OverviewPage(QWidget):
    """Home hub with atmospheric SilkHeroBanner, 4 tool cards, and recent activity feed."""

    navigate_requested = Signal(str)  # "shots" | "video" | "yt" | "mp3" | "trim" | "dev" | "settings"
    capture_requested = Signal(str)  # "area" | "full"
    record_requested = Signal(str)  # "area" | "full"
    pick_color_requested = Signal()

    def __init__(
        self,
        settings: AppSettings,
        media_library: Optional[MediaLibraryService] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.media_library = media_library
        self._entries: list[ActivityEntry] = []
        self._shots_count: int = 0
        self._yt_dlp_version: str = ""

        self._build_ui()
        self.apply_theme(settings.ui_theme, settings.ui_accent)
        self.refresh_from_settings()
        self._render_activity()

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
        root.setSpacing(16)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # 1. Atmospheric ShiftApp Silk Hero Banner
        self.hero = SilkHeroBanner()
        hl = QVBoxLayout(self.hero)
        hl.setContentsMargins(20, 18, 20, 18)
        hl.setSpacing(10)

        eyebrow_row = QHBoxLayout()
        eyebrow_row.setSpacing(8)
        self.hero_eyebrow = QLabel("●  Мультитул готов")
        self.hero_eyebrow.setObjectName("TagOk")
        eyebrow_row.addWidget(self.hero_eyebrow)
        eyebrow_row.addStretch()

        self.hero_hk_pill = QLabel("")
        self.hero_hk_pill.setObjectName("KbdPill")
        eyebrow_row.addWidget(self.hero_hk_pill)
        hl.addLayout(eyebrow_row)

        hero_title = QLabel("Быстрые действия под рукой")
        hero_title.setStyleSheet("font-size: 20px; font-weight: 700; background: transparent;")
        hl.addWidget(hero_title)

        hero_sub = QLabel(
            "Мгновенные скриншоты, запись экрана в MP4/GIF, сжатие видео под Telegram, "
            "YouTube, пакетный MP3, нарезка аудио и офлайн Dev-карман."
        )
        hero_sub.setObjectName("MutedLabel")
        hero_sub.setWordWrap(True)
        hl.addWidget(hero_sub)

        cta_row = FlowLayout(h_spacing=8, v_spacing=8)

        self.hero_area_btn = QPushButton(" Выделить область")
        self.hero_area_btn.setObjectName("PrimaryButton")
        bind_icon(self.hero_area_btn, "area", 20, variant="on_accent")
        self.hero_area_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hero_area_btn.clicked.connect(lambda: self.capture_requested.emit("area"))
        cta_row.addWidget(self.hero_area_btn)

        self.hero_rec_btn = QPushButton(" Запись экрана")
        self.hero_rec_btn.setObjectName("SoftButton")
        bind_icon(self.hero_rec_btn, "record", 24)
        self.hero_rec_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hero_rec_btn.clicked.connect(lambda: self.record_requested.emit("area"))
        cta_row.addWidget(self.hero_rec_btn)

        self.hero_full_btn = QPushButton(" Весь экран")
        bind_icon(self.hero_full_btn, "screen", 24)
        self.hero_full_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hero_full_btn.clicked.connect(lambda: self.capture_requested.emit("full"))
        cta_row.addWidget(self.hero_full_btn)

        self.pick_quick_btn = QPushButton("Пипетка")
        self.pick_quick_btn.setObjectName("GhostButton")
        self.pick_quick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pick_quick_btn.clicked.connect(self.pick_color_requested.emit)
        cta_row.addWidget(self.pick_quick_btn)

        self.dev_quick_btn = QPushButton("Dev-карман")
        self.dev_quick_btn.setObjectName("GhostButton")
        self.dev_quick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dev_quick_btn.clicked.connect(lambda: self.navigate_requested.emit("dev"))
        cta_row.addWidget(self.dev_quick_btn)
        hl.addLayout(cta_row)
        root.addWidget(self.hero)

        # 2. Quick-Launch Modules (Dynamic 2-Col Grid)
        mod_head = QHBoxLayout()
        mod_lbl = QLabel("Инструменты")
        mod_lbl.setObjectName("DropTitle")
        mod_head.addWidget(mod_lbl)
        mod_head.addStretch()

        cfg_link = QPushButton("Настроить правила и папки  →")
        cfg_link.setObjectName("GhostButton")
        cfg_link.setCursor(Qt.CursorShape.PointingHandCursor)
        cfg_link.clicked.connect(lambda: self.navigate_requested.emit("settings"))
        mod_head.addWidget(cfg_link)
        root.addLayout(mod_head)

        self._mod_grid = QGridLayout()
        self._mod_grid.setHorizontalSpacing(12)
        self._mod_grid.setVerticalSpacing(12)

        self.card_shots = _ModuleQuickCard(
            "shots",
            "Скриншоты и редактор",
            "Область или весь экран, мгновенный буфер, разметка и библиотека скринов.",
        )
        self.card_shots.clicked.connect(lambda: self.navigate_requested.emit("shots"))

        self.card_video = _ModuleQuickCard(
            "record",
            "Запись экрана и видео",
            "Запись области в MP4/GIF, сжатие под Telegram < 20 МБ, обрезка и удаление звука.",
        )
        self.card_video.clicked.connect(lambda: self.navigate_requested.emit("video"))

        self.card_images = _ModuleQuickCard(
            "images",
            "Конвертер изображений",
            "Пакетно: WebP, JPG, PNG, сборка ICO (16..256), ресайз и очистка EXIF.",
        )
        self.card_images.clicked.connect(lambda: self.navigate_requested.emit("images"))

        self.card_yt = _ModuleQuickCard(
            "youtube",
            "Мультисервисный загрузчик",
            "YouTube, YT Music, VK, Rutube, SoundCloud, Twitch, Bandcamp, TikTok · превью и плейлисты.",
        )
        self.card_yt.clicked.connect(lambda: self.navigate_requested.emit("yt"))

        self.card_mp3 = _ModuleQuickCard(
            "mp3",
            "Видео → MP3",
            "Пакетное извлечение звука из MP4, MKV, MOV, AVI и WebM перетаскиванием.",
        )
        self.card_mp3.clicked.connect(lambda: self.navigate_requested.emit("mp3"))

        self.card_trim = _ModuleQuickCard(
            "trim",
            "Нарезка аудио",
            "Прослушивание в реальном времени, звуковая волна и точное сохранение фрагментов.",
        )
        self.card_trim.clicked.connect(lambda: self.navigate_requested.emit("trim"))

        self.card_dev = _ModuleQuickCard(
            "dev",
            "Dev-карман и Пипетка цвета",
            "100% локально: сравнение Diff, JSON-форматтер, декодер Base64/JWT, пароли/хеши, Timestamp и лупа 11×11.",
        )
        self.card_dev.clicked.connect(lambda: self.navigate_requested.emit("dev"))

        self._module_cards: list[tuple[str, _ModuleQuickCard]] = [
            ("shots", self.card_shots),
            ("video", self.card_video),
            ("images", self.card_images),
            ("yt", self.card_yt),
            ("mp3", self.card_mp3),
            ("trim", self.card_trim),
            ("dev", self.card_dev),
        ]
        self._mod_grid.setColumnStretch(0, 1)
        self._mod_grid.setColumnStretch(1, 1)
        root.addLayout(self._mod_grid)
        self.apply_enabled_modules()

        # 3. Recent Activity Card
        act_head = QHBoxLayout()
        act_lbl = QLabel("Последняя активность")
        act_lbl.setObjectName("DropTitle")
        act_head.addWidget(act_lbl)
        act_head.addStretch()

        self.clear_act_btn = QPushButton("Очистить")
        self.clear_act_btn.setObjectName("SmallButton")
        self.clear_act_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_act_btn.clicked.connect(self._clear_activity)
        act_head.addWidget(self.clear_act_btn)
        root.addLayout(act_head)

        self.activity_card = make_card()
        ac_l = QVBoxLayout(self.activity_card)
        ac_l.setContentsMargins(12, 12, 12, 12)
        ac_l.setSpacing(6)

        self.activity_container = QWidget()
        self.activity_container.setStyleSheet("background: transparent;")
        self.activity_layout = QVBoxLayout(self.activity_container)
        self.activity_layout.setContentsMargins(0, 0, 0, 0)
        self.activity_layout.setSpacing(6)
        ac_l.addWidget(self.activity_container)

        root.addWidget(self.activity_card)
        root.addStretch(1)

    def apply_enabled_modules(self) -> None:
        """Show only enabled modules in hero CTAs and reflow the 2-column card grid cleanly."""
        shots_on = self.settings.is_module_enabled("shots")
        video_on = self.settings.is_module_enabled("video")
        pipette_on = self.settings.is_module_enabled("pipette")
        dev_on = self.settings.is_module_enabled("dev")

        self.hero_area_btn.setVisible(shots_on)
        self.hero_full_btn.setVisible(shots_on)
        self.hero_rec_btn.setVisible(video_on)
        self.pick_quick_btn.setVisible(pipette_on)
        self.dev_quick_btn.setVisible(dev_on)

        # Clear grid positions without deleting cards, then re-pack visible ones cleanly
        while self._mod_grid.count():
            self._mod_grid.takeAt(0)

        visible_cards: list[_ModuleQuickCard] = []
        for key, card in self._module_cards:
            if self.settings.is_module_enabled(key):
                visible_cards.append(card)
            else:
                card.setVisible(False)

        total = len(visible_cards)
        for idx, card in enumerate(visible_cards):
            row = idx // 2
            col = idx % 2
            is_last_odd = (idx == total - 1) and (total % 2 == 1)
            if is_last_odd:
                self._mod_grid.addWidget(card, row, 0, 1, 2)
            else:
                self._mod_grid.addWidget(card, row, col)
            card.setVisible(True)

    def apply_theme(self, theme_name: str, accent_name: str) -> None:
        self.hero.set_theme(theme_name, accent_name)
        for card in (
            self.card_shots,
            self.card_video,
            self.card_images,
            self.card_yt,
            self.card_mp3,
            self.card_trim,
            self.card_dev,
        ):
            card.set_icon_theme(theme_name, accent_name)

    def set_shots_count(self, count: int) -> None:
        self._shots_count = count
        self.refresh_from_settings()

    def set_yt_dlp_version(self, version: str) -> None:
        self._yt_dlp_version = version
        self.refresh_from_settings()

    def refresh_from_settings(self) -> None:
        screens_n = len(QGuiApplication.screens())
        mon_word = "монитор" if screens_n == 1 else ("монитора" if 2 <= screens_n <= 4 else "мониторов")
        self.hero_eyebrow.setText(f"●  Готов к работе  ·  {screens_n} {mon_word}  ·  FFmpeg + yt-dlp")

        area_hk = get_hotkey_label(self.settings.shot_hotkey_area)
        full_hk = get_hotkey_label(self.settings.shot_hotkey_full)
        self.hero_area_btn.setText(" Выделить область")
        self.hero_area_btn.setToolTip(f"Скриншот области ({area_hk})" if area_hk else "Скриншот области")
        self.hero_full_btn.setText(" Весь экран")
        self.hero_full_btn.setToolTip(f"Скриншот всего экрана ({full_hk})" if full_hk else "Скриншот всего экрана")
        if area_hk:
            self.hero_hk_pill.setText(area_hk)
            self.hero_hk_pill.setToolTip(f"Горячая клавиша области: {area_hk}")
            self.hero_hk_pill.setVisible(True)
        else:
            self.hero_hk_pill.setVisible(False)

        counts = (
            self.media_library.get_counts()
            if self.media_library is not None
            else {"shots": self._shots_count, "yt": 0, "mp3": 0, "trim": 0}
        )
        shots_n = max(self._shots_count, counts.get("shots", 0))
        self.card_shots.set_badges(
            area_hk or "Горячие клавиши откл.",
            f"В библиотеке: {shots_n}  ·  {self.settings.shot_format.upper()}",
            ok_style=True,
        )

        rec_hk = get_hotkey_label(self.settings.rec_hotkey)
        rec_n = counts.get("rec", 0)
        self.card_video.set_badges(
            rec_hk or f"{self.settings.rec_format.upper()} · {self.settings.rec_fps} fps",
            f"Записей: {rec_n}  ·  \\{WORKSPACE_SUBDIRS['rec']}" if rec_n else f"{self.settings.rec_format.upper()} / GIF · Telegram < 20 МБ",
            ok_style=True,
        )

        img_n = counts.get("img", 0)
        img_rule = (
            f"\\{WORKSPACE_SUBDIRS['img']}"
            if self.settings.img_output_mode == "workspace"
            else ("Исходник" if self.settings.img_output_mode == "source" else "Своя папка")
        )
        self.card_images.set_badges(
            f"{self.settings.img_format.upper()} · {self.settings.img_quality}%",
            f"Файлов: {img_n} · {img_rule}" if img_n else f"EXIF-очистка · {img_rule}",
            ok_style=bool(img_n),
        )

        yt_badge = f"yt-dlp {self._yt_dlp_version}" if self._yt_dlp_version else "yt-dlp готов"
        yt_parts: list[str] = [f"Файлов: {counts.get('yt', 0)}"]
        if self.settings.yt_proxy:
            yt_parts.append("Прокси")
        if self.settings.yt_cookies_browser != "none":
            yt_parts.append(f"Cookies: {self.settings.yt_cookies_browser}")
        self.card_yt.set_badges(
            yt_badge,
            " · ".join(yt_parts),
            ok_style=bool(counts.get("yt", 0) or self.settings.yt_proxy or self.settings.yt_cookies_browser != "none"),
        )

        mp3_rule = (
            f"\\{WORKSPACE_SUBDIRS['mp3']}"
            if self.settings.mp3_output_mode == "workspace"
            else ("Исходник" if self.settings.mp3_output_mode == "source" else "Своя папка")
        )
        mp3_n = counts.get("mp3", 0)
        self.card_mp3.set_badges(
            f"{self.settings.mp3_bitrate} кбит/с",
            f"MP3: {mp3_n} · {mp3_rule}" if mp3_n else mp3_rule,
            ok_style=bool(mp3_n),
        )

        trim_rule = (
            f"\\{WORKSPACE_SUBDIRS['trim']}"
            if self.settings.trim_output_mode == "workspace"
            else ("Исходник" if self.settings.trim_output_mode == "source" else "Своя папка")
        )
        trim_n = counts.get("trim", 0)
        self.card_trim.set_badges(
            "Волна + плеер",
            f"Нарезок: {trim_n} · {trim_rule}" if trim_n else trim_rule,
            ok_style=bool(trim_n),
        )

        pick_hk = get_hotkey_label(self.settings.picker_hotkey)
        colors_n = len(self.settings.recent_colors)
        dev_meta = f"Пипетка: {pick_hk}" if pick_hk else "Офлайн-утилиты"
        if colors_n:
            dev_meta += f" · Цветов: {colors_n}"
        self.card_dev.set_badges(
            "Diff · JSON · JWT · Хеши · Цвета",
            dev_meta,
            ok_style=True,
        )

    def add_activity(
        self,
        icon: str,
        title: str,
        tool_label: str,
        meta: str = "",
        callback: Optional[Callable[[], None]] = None,
    ) -> None:
        entry = ActivityEntry(
            icon=icon,
            title=title,
            tool_label=tool_label,
            meta=meta,
            timestamp=datetime.now().strftime("%H:%M"),
            callback=callback,
        )
        self._entries.insert(0, entry)
        if len(self._entries) > 8:
            self._entries.pop()
        self._render_activity()

    def _clear_activity(self) -> None:
        self._entries.clear()
        self._render_activity()

    def _render_activity(self) -> None:
        while self.activity_layout.count():
            child = self.activity_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        self.clear_act_btn.setEnabled(bool(self._entries))

        if not self._entries:
            area_hk = get_hotkey_label(self.settings.shot_hotkey_area)
            hint = (
                f"Пока действий в этой сессии нет. Нажмите {area_hk} для мгновенного скриншота "
                "или выберите любой инструмент выше."
                if area_hk
                else "Пока действий в этой сессии нет. Выберите любой инструмент выше, чтобы начать."
            )
            empty = QLabel(hint)
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(12, 16, 12, 16)
            self.activity_layout.addWidget(empty)
            return

        for entry in self._entries:
            row = _ActivityRow(entry)
            if entry.callback is not None:
                row.clicked.connect(entry.callback)
            self.activity_layout.addWidget(row)
