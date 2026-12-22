"""Multi-service Media Downloader workspace (YouTube, VK, Rutube, SoundCloud, Twitch, Bandcamp, TikTok, Vimeo)."""

from __future__ import annotations

from pathlib import Path
from time import monotonic
from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal, QTimer, QUrl
from PySide6.QtGui import QIcon, QPixmap, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import (
    BITRATE_OPTIONS,
    BROWSER_COOKIES_OPTIONS,
    QUALITY_OPTIONS,
    VIDEO_EXTENSIONS,
    AppSettings,
    get_assets_dir,
    open_file_default,
    open_in_explorer,
    ensure_and_open_dir,
    safe_is_file,
    save_settings,
)
from .download_dialog import choose_cookie_source, confirm_playlist
from .icons import SkeuoIconLabel, bind_icon
from .styles import FlowLayout, SegmentedControl, TechnicalLogSection, make_card, set_banner
from .tool_controls import icon_action
from .toast import show_toast
from .workers import (
    MediaPreviewWorker,
    YouTubeDownloadWorker,
    detect_media_service,
    format_eta,
)


class YouTubeTab(QWidget):
    """Multi-service URL downloader with auto-detection, live preview card, and playlist support."""

    send_to_trim_requested = Signal(str)
    send_to_video_requested = Signal(str)
    send_to_video_trim_requested = Signal(str)
    open_settings_requested = Signal(str)  # "yt"
    media_created = Signal(str, str)  # category, file_path
    activity_logged = Signal(str, str, str, str, object)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._download_worker: Optional[YouTubeDownloadWorker] = None
        self._preview_worker: Optional[MediaPreviewWorker] = None
        self._preview_context = None
        self._playlist_size = None
        self._start_after_preview = False
        self._last_downloaded_file: str = ""
        self._downloaded_signature: Optional[tuple[str, str, str, int, bool]] = None
        self._active_download_signature: Optional[tuple[str, str, str, int, bool]] = None
        self._last_title: str = ""
        self._detected_service: str = ""
        self._service_id = ""
        self._paused_until = 0.0
        self._download_detail = ""
        self._started_at = self._last_event = 0.0
        self._elapsed = QTimer(self, interval=1000)
        self._elapsed.timeout.connect(self._refresh_elapsed)
        self._loading = False

        self._build_ui()
        self.sync_from_settings()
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

        # 1. Multi-service URL input card
        url_card = make_card()
        uc_layout = QVBoxLayout(url_card)
        uc_layout.setContentsMargins(16, 14, 16, 14)
        uc_layout.setSpacing(9)

        url_head = QHBoxLayout()
        url_label = QLabel("Ссылка на видео, трек или плейлист")
        url_label.setObjectName("SectionTitle")
        url_head.addWidget(SkeuoIconLabel("youtube", 34))
        url_head.addWidget(url_label)

        self.service_pill = QLabel("")
        self.service_pill.hide()
        self.service_pill.setObjectName("TagNeutral")
        url_head.addWidget(self.service_pill)
        url_head.addStretch()
        self.open_folder_btn = icon_action("Открыть папку", "open_folder", self._open_output_folder)
        self.settings_btn = icon_action("Папка, прокси, cookies, yt-dlp", "settings",
                                        lambda: self.open_settings_requested.emit("yt"))
        url_head.addWidget(self.open_folder_btn)
        url_head.addWidget(self.settings_btn)
        uc_layout.addLayout(url_head)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(
            "Вставьте ссылку на видео, трек или плейлист"
        )
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.textChanged.connect(self._on_url_changed)
        self.url_edit.returnPressed.connect(self._start_download)
        url_row.addWidget(self.url_edit, stretch=1)

        self.paste_btn = QPushButton("Вставить")
        bind_icon(self.paste_btn, "paste", 17, variant="action")
        self.paste_btn.setObjectName("SoftButton")
        self.paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_btn.clicked.connect(self._paste_from_clipboard)
        url_row.addWidget(self.paste_btn)

        self.preview_btn = QPushButton("Проверить")
        bind_icon(self.preview_btn, "test_link", 17, variant="action")
        self.preview_btn.setToolTip("Загрузить название, длительность и превью до скачивания")
        self.preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_btn.clicked.connect(self._fetch_preview)
        url_row.addWidget(self.preview_btn)
        uc_layout.addLayout(url_row)

        notice_row = QHBoxLayout()
        self.music_notice = QLabel()
        self.music_notice.setObjectName("MutedLabel")
        self.music_notice.setWordWrap(True)
        notice_row.addWidget(self.music_notice, 1)
        self.music_open = QPushButton("Открыть в сервисе")
        self.music_open.clicked.connect(self._open_music)
        notice_row.addWidget(self.music_open)
        uc_layout.addLayout(notice_row)
        self.music_notice.hide()
        self.music_open.hide()

        # These indicate the detected source. URLs always come from the user.
        sources = FlowLayout(h_spacing=6, v_spacing=4)
        self.source_badges = {}
        for key, title, mark in (
            ("youtube", "YouTube", "youtube"), ("yt_music", "YouTube Music", "music"),
            ("vk_video", "VK Видео", "vk"), ("vk_audio", "VK Музыка", "vk"),
        ):
            badge = QFrame()
            badge.setObjectName("SourceBadge")
            row = QHBoxLayout(badge)
            row.setContentsMargins(8, 3, 8, 3)
            row.setSpacing(5)
            logo = QLabel()
            icon = QIcon(str(get_assets_dir() / "icons" / "brands" / (mark + ".svg")))
            logo.setPixmap(icon.pixmap(QSize(21, 21), self.devicePixelRatioF()))
            row.addWidget(logo)
            row.addWidget(QLabel(title))
            sources.addWidget(badge)
            self.source_badges[key] = badge
        more = QLabel("Rutube · SoundCloud · Twitch · Bandcamp · TikTok · Vimeo · Дзен")
        more.setObjectName("ToolHint")
        sources.addWidget(more)
        uc_layout.addLayout(sources)

        # Optional live preview strip inside URL card (revealed after "Проверить")
        self.preview_frame = QFrame()
        self.preview_frame.setObjectName("Card")
        self.preview_frame.setVisible(False)
        pf_l = QHBoxLayout(self.preview_frame)
        pf_l.setContentsMargins(10, 8, 12, 8)
        pf_l.setSpacing(12)

        self.thumb_lbl = QLabel()
        self.thumb_lbl.setFixedSize(136, 76)
        self.thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb_lbl.setStyleSheet(
            "background-color: #0b1017; border-radius: 7px; border: 1px solid #263142;"
        )
        pf_l.addWidget(self.thumb_lbl)

        pv_text = QVBoxLayout()
        pv_text.setSpacing(4)
        self.pv_title_lbl = QLabel("")
        self.pv_title_lbl.setObjectName("VideoTitle")
        self.pv_title_lbl.setWordWrap(True)
        pv_text.addWidget(self.pv_title_lbl)

        self.pv_meta_lbl = QLabel("")
        self.pv_meta_lbl.setObjectName("MutedLabel")
        pv_text.addWidget(self.pv_meta_lbl)
        pv_text.addStretch()
        pf_l.addLayout(pv_text, stretch=1)
        uc_layout.addWidget(self.preview_frame)

        root.addWidget(url_card)

        # 2. Format, Quality, Playlist & Settings chips card
        opts_card = make_card()
        oc_layout = QVBoxLayout(opts_card)
        oc_layout.setContentsMargins(16, 14, 16, 14)
        oc_layout.setSpacing(11)

        mode_row = FlowLayout(h_spacing=10, v_spacing=8)

        fmt_grp = QWidget()
        fg = QHBoxLayout(fmt_grp)
        fg.setContentsMargins(0, 0, 0, 0)
        fg.setSpacing(8)
        mode_label = QLabel("Формат:")
        mode_label.setObjectName("SectionTitle")
        fg.addWidget(mode_label)
        self.mode_segmented = SegmentedControl(
            [("video", "Видео (MP4)"), ("audio", "Аудио (MP3)")]
        )
        self.mode_segmented.changed.connect(self._on_mode_changed)
        fg.addWidget(self.mode_segmented)
        mode_row.addWidget(fmt_grp)

        self.quality_grp = QWidget()
        qg = QHBoxLayout(self.quality_grp)
        qg.setContentsMargins(0, 0, 0, 0)
        qg.setSpacing(8)
        self.quality_label = QLabel("Качество:")
        self.quality_label.setObjectName("SectionTitle")
        qg.addWidget(self.quality_label)
        self.quality_combo = QComboBox()
        self.quality_combo.setMinimumWidth(124)
        for q in QUALITY_OPTIONS:
            self.quality_combo.addItem(q, q)
        self.quality_combo.currentIndexChanged.connect(self._save_current_settings)
        qg.addWidget(self.quality_combo)
        mode_row.addWidget(self.quality_grp)

        self.bitrate_grp = QWidget()
        bg = QHBoxLayout(self.bitrate_grp)
        bg.setContentsMargins(0, 0, 0, 0)
        bg.setSpacing(8)
        self.bitrate_label = QLabel("Битрейт:")
        self.bitrate_label.setObjectName("SectionTitle")
        bg.addWidget(self.bitrate_label)
        self.bitrate_combo = QComboBox()
        self.bitrate_combo.setMinimumWidth(148)
        for br in BITRATE_OPTIONS:
            suffix = " (по умолч.)" if br == 192 else ""
            self.bitrate_combo.addItem(f"{br} кбит/с{suffix}", br)
        self.bitrate_combo.currentIndexChanged.connect(self._save_current_settings)
        bg.addWidget(self.bitrate_combo)
        mode_row.addWidget(self.bitrate_grp)

        self.playlist_cb = QCheckBox("Весь плейлист")
        self.playlist_cb.setToolTip(
            "Если ссылка ведёт на плейлист/альбом — скачать все элементы в отдельную подпапку"
        )
        self.playlist_cb.toggled.connect(lambda _c: self._update_controls_state())
        mode_row.addWidget(self.playlist_cb)
        oc_layout.addLayout(mode_row)

        chips_row = QHBoxLayout()
        self.proxy_pill = QLabel("")
        self.proxy_pill.setObjectName("TagNeutral")
        chips_row.addWidget(self.proxy_pill)

        self.cookies_btn = QPushButton("Cookies: выкл")
        bind_icon(self.cookies_btn, "cookies", 17, variant="action")
        self.cookies_btn.setObjectName("SmallButton")
        self.cookies_btn.setToolTip("Быстро переключить или отключить cookies браузера для загрузчика")
        self.cookies_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cookies_btn.clicked.connect(self._open_cookies_menu)
        self.safety_hint = QLabel()
        self.safety_hint.setObjectName("MutedLabel")
        self.safety_hint.setWordWrap(True)
        chips_row.addWidget(self.safety_hint, 1)
        oc_layout.addLayout(chips_row)

        root.addWidget(opts_card)

        # 3. Status & Progress card
        status_card = self.status_card = make_card()
        st_layout = QVBoxLayout(status_card)
        st_layout.setContentsMargins(16, 14, 16, 14)
        st_layout.setSpacing(8)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.video_title_label = QLabel("Название: —")
        self.video_title_label.setObjectName("VideoTitle")
        self.video_title_label.setWordWrap(True)
        title_row.addWidget(self.video_title_label, stretch=1)

        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("PercentLabel")
        title_row.addWidget(self.percent_label)
        st_layout.addLayout(title_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        st_layout.addWidget(self.progress_bar)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(12)
        self.stage_label = QLabel("Статус: ожидание ссылки")
        self.stage_label.setObjectName("MutedLabel")
        metrics_row.addWidget(self.stage_label)

        metrics_row.addStretch()

        self.speed_label = QLabel("Скорость: —")
        self.speed_label.setObjectName("MutedLabel")
        metrics_row.addWidget(self.speed_label)

        self.detail_label = QLabel("")
        self.detail_label.setObjectName("MutedLabel")
        self.detail_label.setWordWrap(True)
        st_layout.addLayout(metrics_row)
        st_layout.addWidget(self.detail_label)

        self.banner_label = QLabel()
        self.banner_label.setObjectName("BannerNormal")
        self.banner_label.setWordWrap(True)
        st_layout.addWidget(self.banner_label)

        root.addWidget(status_card)
        status_card.hide()

        # 4. Action buttons (wraps cleanly on narrow windows)
        actions = FlowLayout(h_spacing=8, v_spacing=8)

        self.download_btn = QPushButton(" Скачать")
        self.download_btn.setObjectName("PrimaryButton")
        bind_icon(self.download_btn, "youtube", 20, variant="on_accent")
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.clicked.connect(self._start_download)
        actions.addWidget(self.download_btn)
        actions.addWidget(self.cookies_btn)

        self.open_file_btn = QPushButton(" Открыть файл")
        self.open_file_btn.setObjectName("PrimaryButton")
        bind_icon(self.open_file_btn, "open_file", 20, variant="on_accent")
        self.open_file_btn.setToolTip("Открыть скачанный файл в системном плеере")
        self.open_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_file_btn.clicked.connect(self._open_downloaded_file)
        self.open_file_btn.setVisible(False)
        actions.addWidget(self.open_file_btn)

        self.reveal_btn = QPushButton("  В папке")
        self.reveal_btn.setObjectName("SmallButton")
        bind_icon(self.reveal_btn, "open_folder", 18)
        self.reveal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reveal_btn.clicked.connect(lambda: self._open_downloaded_file(reveal=True))
        actions.addWidget(self.reveal_btn)

        self.redownload_btn = QPushButton("Скачать заново")
        bind_icon(self.redownload_btn, "again", 17, variant="action")
        self.redownload_btn.setObjectName("SmallButton")
        self.redownload_btn.setToolTip("Повторно скачать этот же ролик")
        self.redownload_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.redownload_btn.clicked.connect(self._start_download)
        self.redownload_btn.setVisible(False)
        actions.addWidget(self.redownload_btn)

        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_work)
        actions.addWidget(self.cancel_btn)

        self.compress_result_btn = QPushButton("Сжать видео…")
        bind_icon(self.compress_result_btn, "compress", 17, variant="action")
        self.compress_result_btn.setObjectName("SoftButton")
        self.compress_result_btn.setToolTip("Сжатие видео")
        self.compress_result_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.compress_result_btn.clicked.connect(self._send_result_to_video)
        actions.addWidget(self.compress_result_btn)

        self.trim_result_btn = QPushButton("Нарезка аудио")
        bind_icon(self.trim_result_btn, "cut", 17, variant="action")
        self.trim_result_btn.setObjectName("SoftButton")
        self.trim_result_btn.setToolTip("Открыть скачанный файл в «Нарезке аудио»")
        self.trim_result_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trim_result_btn.clicked.connect(self._send_result_to_trim)
        actions.addWidget(self.trim_result_btn)

        self.cut_video_btn = QPushButton("Нарезка видео")
        self.cut_video_btn.setObjectName("SoftButton")
        bind_icon(self.cut_video_btn, "video_cut", 18)
        self.cut_video_btn.clicked.connect(lambda: self.send_to_video_trim_requested.emit(self._last_downloaded_file))
        actions.addWidget(self.cut_video_btn)

        root.addLayout(actions)

        # 5. Expandable technical log
        self.tech_log = TechnicalLogSection()
        root.addWidget(self.tech_log)
        self.tech_log.hide()
        root.addStretch(1)

    # ---------- URL Auto-Detection & Preview ----------
    def _open_music(self) -> None:
        text = self.url_edit.text().strip()
        if detect_media_service(text)[0] in {"yandex_music", "spotify"}:
            QDesktopServices.openUrl(QUrl(text))

    def _on_url_changed(self, text: str) -> None:
        self._playlist_size = None
        self._start_after_preview = False
        self.playlist_cb.setChecked(False)
        self.status_card.hide()
        self.tech_log.hide()
        self.preview_frame.hide()
        svc_id, label, is_audio, looks_pl = detect_media_service(text)
        self._detected_service = label
        self._service_id = svc_id
        music = svc_id in {"yandex_music", "spotify"}
        self.music_notice.setVisible(music)
        self.music_open.setVisible(music)
        if music:
            self.music_notice.setText(
                "Spotify не предоставляет MP3 по ссылке. Слушать офлайн можно в приложении Spotify."
                if svc_id == "spotify" else
                "Ссылка распознана. Доступность треков и плейлистов зависит от сервиса. Скачивайте только с разрешения."
            )
        self.service_pill.setVisible(bool(svc_id))
        selected = ("vk_audio" if is_audio else "vk_video") if svc_id == "vk" else svc_id
        for key, chip in self.source_badges.items():
            active = key == selected
            if chip.property("active") != active:
                chip.setProperty("active", active)
                chip.style().unpolish(chip)
                chip.style().polish(chip)
        if not svc_id:
            self.service_pill.clear()
            self.service_pill.setObjectName("TagNeutral")
            self.preview_frame.setVisible(False)
        elif svc_id == "unknown":
            self.service_pill.setText(label)
            self.service_pill.setObjectName("TagNeutral")
        else:
            badge = label + (" · Плейлист" if looks_pl else "")
            self.service_pill.setText(badge)
            self.service_pill.setObjectName("TagNeutral" if music else "TagOk")
            # Auto-suggest audio mode for pure music platforms (YT Music / SoundCloud / Bandcamp)
            if is_audio and not self.is_busy() and self.mode_segmented.value() != "audio":
                self.mode_segmented.set_value("audio", emit=True)
            if looks_pl and not self.is_busy():
                self.playlist_cb.setToolTip("Обнаружена ссылка на плейлист — отметьте, чтобы скачать всё целиком")

        self.service_pill.style().unpolish(self.service_pill)
        self.service_pill.style().polish(self.service_pill)
        self._update_controls_state()

    def _preview_signature(self):
        return (self.url_edit.text().strip(), self.settings.yt_cookies_browser,
                self.settings.yt_cookies_file, self.settings.yt_proxy)

    def _fetch_preview(self, *, for_download: bool = False) -> None:
        if self.is_busy() or self._service_id == "spotify":
            return
        url = self.url_edit.text().strip()
        if not url.startswith(("http://", "https://")):
            self._set_banner("Введите корректную ссылку (https://...), чтобы загрузить превью.", "warning")
            return
        self._preview_context = self._preview_signature()
        self._start_after_preview = for_download
        self._playlist_size = None
        self.preview_btn.setEnabled(False)
        self.preview_btn.setText("Проверка…")
        self._set_banner("Получаем информацию и превью по ссылке…", "normal")

        w = MediaPreviewWorker(
            url=url,
            proxy=self.settings.yt_proxy,
            cookies_browser=self.settings.yt_cookies_browser,
            cookies_file=self.settings.yt_cookies_file,
            parent=self,
        )
        w.preview_ready.connect(self._on_preview_ready)
        w.finished.connect(self._on_preview_thread_done)
        self._preview_worker = w
        self._update_controls_state()
        w.start()

    def _on_preview_ready(self, ok: bool, info: dict, err: str) -> None:
        if self._preview_context != self._preview_signature():
            self._start_after_preview = False
            return
        if not ok:
            self._start_after_preview = False
            self.preview_frame.setVisible(False)
            self._set_banner(err or "Не удалось получить превью.", "error")
            show_toast("Не удалось получить превью", err or "Проверьте ссылку или настройки.", kind="error")
            return

        self._playlist_size = int(info.get("playlist_count") or 0) if info.get("is_playlist") else 0
        title = info.get("title", "Без названия")
        self.pv_title_lbl.setText(title)
        self.video_title_label.setText(title)

        meta_parts: list[str] = []
        if info.get("uploader"):
            meta_parts.append(info["uploader"])
        dur = float(info.get("duration") or 0.0)
        if dur > 0:
            meta_parts.append(format_eta(dur))
        if info.get("is_playlist"):
            cnt = int(info.get("playlist_count") or 0)
            meta_parts.append(f"Плейлист ({cnt} элементов)" if cnt else "Размер плейлиста неизвестен.")
        if info.get("extractor"):
            meta_parts.append(info["extractor"])
        self.pv_meta_lbl.setText(" · ".join(meta_parts) if meta_parts else "Готово к загрузке")

        thumb_bytes: bytes = info.get("thumb_bytes") or b""
        if thumb_bytes:
            pm = QPixmap()
            if pm.loadFromData(thumb_bytes):
                scaled = pm.scaled(
                    self.thumb_lbl.size(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.thumb_lbl.setPixmap(scaled)
                self.thumb_lbl.setVisible(True)
            else:
                self.thumb_lbl.setVisible(False)
        else:
            self.thumb_lbl.setVisible(False)

        self.preview_frame.setVisible(True)
        fb = info.get("cookie_fallback")
        if fb:
            self._set_banner(
                f"Превью получено (без cookies — открытый {str(fb).title()} заблокировал файл). Нажмите «Скачать».",
                "success",
            )
        else:
            self._set_banner("Превью получено — выберите формат и нажмите «Скачать».", "success")

    def _on_preview_thread_done(self) -> None:
        self._preview_worker = None
        self.preview_btn.setText("Проверить")
        self._update_controls_state()
        pending, self._start_after_preview = self._start_after_preview, False
        if pending and self._playlist_size is not None and self._preview_context == self._preview_signature():
            self._start_download()

    # ---------- Settings Sync ----------
    def sync_from_settings(self) -> None:
        self._loading = True
        try:
            self.mode_segmented.set_value(
                "audio" if self.settings.yt_mode == "audio" else "video",
                emit=False,
            )
            q_idx = self.quality_combo.findData(self.settings.yt_quality)
            if q_idx >= 0:
                self.quality_combo.setCurrentIndex(q_idx)
            b_idx = self.bitrate_combo.findData(self.settings.yt_audio_bitrate)
            if b_idx >= 0:
                self.bitrate_combo.setCurrentIndex(b_idx)
        finally:
            self._loading = False

        self._sync_mode_visibility()
        self._refresh_settings_pills()
        self._update_controls_state()

    def _refresh_settings_pills(self) -> None:
        yt_dir = self.settings.get_youtube_dir()
        self.open_folder_btn.setToolTip(yt_dir)

        if self.settings.yt_proxy:
            self.proxy_pill.setText("Прокси: вкл.")
            self.proxy_pill.setObjectName("TagOk")
            self.proxy_pill.setToolTip("Прокси: вкл.")
            self.proxy_pill.setVisible(True)
        else:
            self.proxy_pill.setVisible(False)
        self.proxy_pill.style().unpolish(self.proxy_pill)
        self.proxy_pill.style().polish(self.proxy_pill)

        cookies_map = dict(BROWSER_COOKIES_OPTIONS)
        cb = self.settings.yt_cookies_browser
        self.safety_hint.setText(
            "Для открытых ссылок лучше без cookies. Сервис видит ваш IP. Сохраняйте только разрешённые материалы."
            if cb == "none" else
            "Cookies включены. Проверки ссылок и загрузки могут быть связаны с аккаунтом. Есть риск блокировки."
        )
        if cb == "file":
            self.cookies_btn.setText("Cookies: файл")
            self.cookies_btn.setObjectName("SoftSmallButton")
            self.cookies_btn.setToolTip(self.settings.yt_cookies_file or "Нажмите, чтобы выбрать файл cookies.txt")
        elif cb != "none":
            bname = cookies_map.get(cb, cb)
            self.cookies_btn.setText(f"Cookies: {bname}")
            self.cookies_btn.setObjectName("SoftSmallButton")
            self.cookies_btn.setToolTip(
                f"Активны cookies {bname}. Если браузер открыт и блокирует файл, PrismTools автоматически скачает без них. Нажмите, чтобы переключить."
            )
        else:
            self.cookies_btn.setText("Cookies: выкл")
            self.cookies_btn.setObjectName("SmallButton")
            self.cookies_btn.setToolTip("Cookies отключены (рекомендуется для открытых видео). Нажмите, чтобы выбрать.")
        self.cookies_btn.style().unpolish(self.cookies_btn)
        self.cookies_btn.style().polish(self.cookies_btn)

    def _open_cookies_menu(self) -> None:
        menu = QMenu(self)
        for code, title in BROWSER_COOKIES_OPTIONS:
            label = f"✓ {title}" if self.settings.yt_cookies_browser == code else f"   {title}"
            act = menu.addAction(label)
            act.triggered.connect(lambda _c=False, c=code: self._set_cookies_mode_quick(c))
        menu.exec(self.cookies_btn.mapToGlobal(self.cookies_btn.rect().bottomLeft()))

    def _set_cookies_mode_quick(self, code: str) -> None:
        if not self.is_busy() and choose_cookie_source(self, self.settings, code):
            self._playlist_size = None
            self._refresh_settings_pills()

    def _save_current_settings(self) -> None:
        if self._loading:
            return
        self.settings.yt_mode = self.mode_segmented.value()
        self.settings.yt_quality = str(self.quality_combo.currentData())
        self.settings.yt_audio_bitrate = int(self.bitrate_combo.currentData())
        save_settings(self.settings)
        self._update_controls_state()

    def _on_mode_changed(self, _mode: str) -> None:
        self._sync_mode_visibility()
        self._save_current_settings()

    def _sync_mode_visibility(self) -> None:
        is_video = self.mode_segmented.value() == "video"
        self.quality_grp.setVisible(is_video)
        self.bitrate_grp.setVisible(not is_video)

    def apply_theme(self, _theme_name: str, _accent_name: Optional[str] = None) -> None:
        pass

    def _set_banner(self, text: str, kind: str = "normal") -> None:
        self.status_card.show()
        set_banner(self.banner_label, text, kind)

    def _paste_from_clipboard(self) -> None:
        text = QApplication.clipboard().text().strip()
        if text:
            self.url_edit.setText(text)
            self.url_edit.setFocus()

    def paste_and_focus(self) -> None:
        """Called from Mini Tray Popover 'Скачать из буфера'."""
        self._paste_from_clipboard()
        self.url_edit.setFocus()
        self.url_edit.selectAll()

    # ---------- Download ----------
    def _start_download(self) -> None:
        if self.is_busy() or self._service_id == "spotify":
            return

        url = self.url_edit.text().strip()
        if not url:
            self._set_banner("Вставьте ссылку на видео, трек или плейлист.", "warning")
            self.url_edit.setFocus()
            return

        if not (url.startswith("http://") or url.startswith("https://")):
            self._set_banner(
                "Ссылка должна начинаться с http:// или https://.",
                "warning",
            )
            return

        playlist_limit = None
        if self.playlist_cb.isChecked():
            if self._preview_context != self._preview_signature() or self._playlist_size is None:
                self._fetch_preview(for_download=True)
                return
            count = self._playlist_size
            if not count or count >= self.settings.yt_playlist_confirm:
                if not confirm_playlist(self, self.settings, count):
                    self._set_banner("Загрузка плейлиста отменена.", "normal")
                    return
            # A playlist can grow between inspection and download.
            playlist_limit = count or None

        out_dir = self.settings.get_youtube_dir()
        if not out_dir:
            self._set_banner("Укажите папку сохранения загрузок в разделе «Настройки».", "warning")
            return
        try:
            Path(out_dir).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

        self._save_current_settings()
        self._last_downloaded_file = ""
        self._downloaded_signature = None
        self._active_download_signature = self._current_download_signature()
        self._last_title = ""
        self.detail_label.hide()
        self.tech_log.show()
        self.tech_log.clear()
        self.video_title_label.setText("Получение данных...")
        self.stage_label.setText("Статус: получение информации...")
        self.speed_label.setText("Скорость: —")
        self.detail_label.setText("")
        self.progress_bar.setRange(0, 0)
        self.percent_label.setText("…")
        self._paused_until = 0.0
        self._started_at = self._last_event = monotonic()
        self._refresh_elapsed()
        self._elapsed.start()

        mode = self.mode_segmented.value()
        quality = str(self.quality_combo.currentData())
        bitrate = int(self.bitrate_combo.currentData())

        self._download_worker = YouTubeDownloadWorker(
            url=url,
            mode=mode,
            quality=quality,
            bitrate=bitrate,
            output_dir=out_dir,
            proxy=self.settings.yt_proxy,
            cookies_browser=self.settings.yt_cookies_browser,
            cookies_file=self.settings.yt_cookies_file,
            download_playlist=self.playlist_cb.isChecked(),
            playlist_pause=self.settings.yt_playlist_pause,
            playlist_limit=playlist_limit,
            parent=self,
        )
        self._download_worker.title_received.connect(self._on_title_received)
        self._download_worker.status_changed.connect(self._on_status_changed)
        self._download_worker.progress_updated.connect(self._on_progress_updated)
        self._download_worker.file_downloaded.connect(lambda fp: self.media_created.emit("yt", fp))
        self._download_worker.log_line.connect(self.tech_log.append_line)
        self._download_worker.finished_download.connect(self._on_download_finished)
        self._download_worker.finished.connect(self._on_download_thread_done)

        self._update_controls_state()
        self._download_worker.start()

    def _refresh_elapsed(self) -> None:
        now = monotonic()
        elapsed = format_eta(now - self._started_at)
        silence = int(now - self._last_event)
        if self._paused_until > now:
            self._set_banner(f"Пауза перед загрузкой · {int(self._paused_until - now) + 1} с", "normal")
            return
        if self._paused_until:
            silence = int(now - self._paused_until)
        if silence >= 10:
            self.speed_label.setText("Скорость: —")
            self.detail_label.setText(self._download_detail.partition(" • осталось")[0])
            self._set_banner(f"Прошло {elapsed} · Нет новых данных о ходе загрузки {silence} с", "warning")
        else:
            self._set_banner(f"Прошло {elapsed}", "normal")

    def _on_title_received(self, title: str) -> None:
        self._last_event = monotonic()
        self._last_title = title
        self.video_title_label.setText(title)

    def _on_status_changed(self, status_text: str) -> None:
        self._last_event = monotonic()
        self.stage_label.setText(f"Статус: {status_text}")

    def _on_progress_updated(self, percent: int, speed_text: str, detail_text: str) -> None:
        self._last_event = monotonic()
        self._paused_until = 0.0
        if detail_text.startswith("Пауза ") and self._download_worker:
            self._paused_until = self._last_event + self._download_worker.playlist_pause
            detail_text = ""
            self._refresh_elapsed()
        if percent < 0:
            self.progress_bar.setRange(0, 0)
            self.percent_label.setText("…")
        else:
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 100)
            clamped = max(0, min(100, percent))
            self.progress_bar.setValue(clamped)
            self.percent_label.setText(f"{clamped}%")

        self.speed_label.setText(f"Скорость: {speed_text}" if speed_text else "Скорость: —")
        self._download_detail = detail_text
        self.detail_label.setText(detail_text)
        self.detail_label.setVisible(bool(detail_text))

    def _on_download_finished(self, success: bool, message: str, file_path: str, cancelled: bool) -> None:
        self._elapsed.stop()
        self.detail_label.hide()
        if not self._last_title:
            self.video_title_label.setText(self._detected_service or "Загрузка")
        self.progress_bar.setRange(0, 100)
        self.speed_label.setText("Скорость: —")

        if cancelled:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self.stage_label.setText("Статус: отменено")
            self.detail_label.setText("")
            self._set_banner("Загрузка отменена пользователем.", "warning")
            show_toast("Загрузка отменена", kind="warning", duration_ms=2600)
        elif success:
            self._last_downloaded_file = file_path
            self._downloaded_signature = self._active_download_signature
            self.progress_bar.setValue(100)
            self.percent_label.setText("100%")
            self.stage_label.setText("Статус: готово")
            self.detail_label.setText("")
            self._set_banner(message, "success")
            if file_path:
                self.media_created.emit("yt", file_path)
            label = Path(file_path).name if file_path else (self._last_title or "Загрузка")
            mode_tag = "MP3" if self.settings.yt_mode == "audio" else "MP4"
            tool_lbl = self._detected_service or "Загрузчик"
            self.activity_logged.emit(
                "youtube",
                label,
                tool_lbl,
                mode_tag,
                (lambda fp=file_path: open_in_explorer(fp, select_file=True)) if file_path else None,
            )
            show_toast(
                "Загрузка завершена",
                label,
                kind="success",
                action_label="Открыть" if safe_is_file(file_path) else "",
                on_action=(lambda fp=file_path: open_file_default(fp)) if safe_is_file(file_path) else None,
            )
        else:
            self.progress_bar.setValue(0)
            self.percent_label.setText("0%")
            self.stage_label.setText("Статус: ошибка")
            self.detail_label.setText("")
            self._set_banner(message, "error")
            show_toast("Ошибка загрузки", message, kind="error")

    def _on_download_thread_done(self) -> None:
        self._elapsed.stop()
        self._download_worker = None
        self._update_controls_state()

    def cancel_work(self) -> None:
        self._start_after_preview = False
        if self._preview_worker is not None and self._preview_worker.isRunning():
            self._preview_worker.cancel()
            self._set_banner("Проверка ссылки отменена.", "normal")
        if self._download_worker is not None and self._download_worker.isRunning():
            self._set_banner("Остановка загрузки...", "warning")
            self.cancel_btn.setEnabled(False)
            self._download_worker.cancel()

    def wait_for_stop(self) -> None:
        self._start_after_preview = False
        if self._preview_worker is not None and self._preview_worker.isRunning():
            self._preview_worker.cancel()
            self._preview_worker.wait(2500)
        if self._download_worker is not None and self._download_worker.isRunning():
            self._download_worker.cancel()
            self._download_worker.wait(5000)

    def is_busy(self) -> bool:
        return self._download_worker is not None or self._preview_worker is not None

    def _send_result_to_trim(self) -> None:
        if safe_is_file(self._last_downloaded_file):
            self.send_to_trim_requested.emit(self._last_downloaded_file)

    def _send_result_to_video(self) -> None:
        if safe_is_file(self._last_downloaded_file):
            self.send_to_video_requested.emit(self._last_downloaded_file)

    def _current_download_signature(self) -> tuple[str, str, str, int, bool]:
        return (
            self.url_edit.text().strip(),
            self.mode_segmented.value(),
            str(self.quality_combo.currentData() or ""),
            int(self.bitrate_combo.currentData() or 192),
            self.playlist_cb.isChecked(),
        )

    def _is_current_downloaded(self) -> bool:
        return (
            not self.is_busy()
            and self._downloaded_signature is not None
            and self._downloaded_signature == self._current_download_signature()
            and safe_is_file(self._last_downloaded_file)
        )

    def _open_downloaded_file(self, *, reveal=False) -> None:
        if safe_is_file(self._last_downloaded_file):
            if reveal:
                open_in_explorer(self._last_downloaded_file, select_file=True)
            else:
                open_file_default(self._last_downloaded_file)
        else:
            # File was moved or deleted externally -> revert button back to "Скачать"
            self._last_downloaded_file = ""
            self._downloaded_signature = None
            self._update_controls_state()

    def _open_output_folder(self) -> None:
        ensure_and_open_dir(self.settings.get_youtube_dir())

    def _update_controls_state(self) -> None:
        busy = self.is_busy()
        has_url = bool(self.url_edit.text().strip()) and self._service_id != "spotify"
        already_done = self._is_current_downloaded()

        self.url_edit.setEnabled(not busy)
        self.paste_btn.setEnabled(not busy)
        self.preview_btn.setEnabled(not busy and has_url)
        self.mode_segmented.setEnabled(not busy)
        self.quality_combo.setEnabled(not busy)
        self.bitrate_combo.setEnabled(not busy)
        self.playlist_cb.setEnabled(not busy and self._service_id != "spotify")
        self.cookies_btn.setEnabled(not busy)

        self.download_btn.setVisible(not already_done)
        self.download_btn.setEnabled(not busy and has_url)
        self.reveal_btn.setVisible(already_done)
        self.reveal_btn.setToolTip(self._last_downloaded_file)
        self.open_file_btn.setVisible(already_done)
        self.open_file_btn.setEnabled(already_done)
        self.redownload_btn.setVisible(already_done)
        self.redownload_btn.setEnabled(already_done and has_url)
        self.cancel_btn.setVisible(busy)
        self.cancel_btn.setEnabled(busy)

        self.update_result_actions()

        folder = self.settings.get_youtube_dir()
        self.open_folder_btn.setEnabled(bool(folder))

    def update_result_actions(self):
        ready = self._is_current_downloaded()
        video = ready and Path(self._last_downloaded_file).suffix.lower() in VIDEO_EXTENSIONS
        self.trim_result_btn.setVisible(ready and self.settings.is_module_enabled("trim"))
        self.cut_video_btn.setVisible(video and self.settings.is_module_enabled("video_trim"))
        self.compress_result_btn.setVisible(video and self.settings.is_module_enabled("compress"))
