"""Tab 4: Fast screenshots, instant bottom-right Legato toast, editor launcher, hotkeys & history."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QPixmap, QScreen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import AppSettings, open_in_explorer, safe_is_dir, safe_is_file, save_settings
from .hotkeys import AREA_HOTKEY_PRESETS, FULL_HOTKEY_PRESETS, get_hotkey_label
from .screenshot_capture import (
    MultiScreenAreaCapture,
    ScreenshotToast,
    capture_active_screen,
    capture_all_screens,
    copy_pixmap_to_clipboard,
    save_pixmap_to_folder,
)
from .screenshot_editor import ScreenshotEditorWindow
from .styles import CollapsibleSection, SegmentedControl, make_card


@dataclass
class ScreenshotRecord:
    record_id: int
    pixmap: QPixmap
    created_at: str
    saved_path: str = ""


class ScreenshotTab(QWidget):
    """Tab widget managing instant screen capture, custom toast, editor, hotkeys, and history."""

    hotkeys_changed = Signal()
    hide_main_window_requested = Signal()
    restore_main_window_requested = Signal()

    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._loading = False
        self._records: list[ScreenshotRecord] = []
        self._next_record_id = 1
        self._active_capture: Optional[MultiScreenAreaCapture] = None
        self._active_toast: Optional[ScreenshotToast] = None
        self._open_editors: list[ScreenshotEditorWindow] = []
        self._hid_window_for_capture = False

        self._build_ui()
        self._load_from_settings()
        self._refresh_button_labels()
        self._render_history()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # 1. Quick Capture Card
        cap_card = make_card()
        cc = QVBoxLayout(cap_card)
        cc.setContentsMargins(14, 12, 14, 12)
        cc.setSpacing(10)

        cap_title = QLabel("Быстрый скриншот")
        cap_title.setObjectName("SectionTitle")
        cc.addWidget(cap_title)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.area_btn = QPushButton("✂  Выделить область")
        self.area_btn.setObjectName("PrimaryButton")
        self.area_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.area_btn.clicked.connect(lambda: self.trigger_capture("area", from_ui=True))
        btn_row.addWidget(self.area_btn)

        self.full_btn = QPushButton("🖥  Весь экран")
        self.full_btn.setObjectName("SoftButton")
        self.full_btn.setToolTip("Захватить монитор под курсором мыши")
        self.full_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.full_btn.clicked.connect(lambda: self.trigger_capture("full", from_ui=True))
        btn_row.addWidget(self.full_btn)

        self.all_screens_btn = QPushButton("Все экраны")
        self.all_screens_btn.setToolTip("Захватить сразу все подключённые мониторы")
        self.all_screens_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.all_screens_btn.clicked.connect(lambda: self.trigger_capture("all", from_ui=True))
        self.all_screens_btn.setVisible(len(QGuiApplication.screens()) > 1)
        btn_row.addWidget(self.all_screens_btn)

        btn_row.addStretch()
        cc.addLayout(btn_row)

        opts_row = QHBoxLayout()
        opts_row.setSpacing(14)

        delay_lbl = QLabel("Задержка:")
        delay_lbl.setObjectName("MutedLabel")
        opts_row.addWidget(delay_lbl)

        self.delay_combo = QComboBox()
        self.delay_combo.setMinimumWidth(135)
        self.delay_combo.addItem("Без задержки", 0)
        self.delay_combo.addItem("3 секунды", 3)
        self.delay_combo.addItem("5 секунд", 5)
        self.delay_combo.currentIndexChanged.connect(self._save_current_settings)
        opts_row.addWidget(self.delay_combo)

        self.hide_window_chk = QCheckBox("Скрывать окно приложения при съёмке")
        self.hide_window_chk.stateChanged.connect(self._save_current_settings)
        opts_row.addWidget(self.hide_window_chk)
        opts_row.addStretch()
        cc.addLayout(opts_row)

        self.status_banner = QLabel(
            "Скриншот мгновенно копируется в буфер (можно сразу жать Ctrl+V) и показывает компактное уведомление внизу."
        )
        self.status_banner.setObjectName("BannerNormal")
        self.status_banner.setWordWrap(True)
        cc.addWidget(self.status_banner)

        root.addWidget(cap_card)

        # 2. Behavior & Save Folder Card
        beh_card = make_card()
        bc = QVBoxLayout(beh_card)
        bc.setContentsMargins(14, 12, 14, 12)
        bc.setSpacing(10)

        after_row = QHBoxLayout()
        after_row.setSpacing(12)
        after_lbl = QLabel("После съёмки:")
        after_lbl.setObjectName("SectionTitle")
        after_row.addWidget(after_lbl)

        self.after_segmented = SegmentedControl(
            [("toast", "Уведомление внизу"), ("editor", "Сразу редактор")]
        )
        self.after_segmented.changed.connect(self._save_current_settings)
        after_row.addWidget(self.after_segmented)
        after_row.addStretch()
        bc.addLayout(after_row)

        self.auto_save_chk = QCheckBox(
            "Автоматически сохранять файл сразу при съёмке (если выключено — сохраняется только по кнопке)"
        )
        self.auto_save_chk.stateChanged.connect(self._save_current_settings)
        bc.addWidget(self.auto_save_chk)

        folder_lbl = QLabel("Папка для сохранения скриншотов:")
        folder_lbl.setObjectName("SectionTitle")
        bc.addWidget(folder_lbl)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setReadOnly(True)
        dir_row.addWidget(self.output_dir_edit, stretch=1)

        self.browse_dir_btn = QPushButton("Обзор...")
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_dir_btn.clicked.connect(self._choose_output_dir)
        dir_row.addWidget(self.browse_dir_btn)

        self.open_dir_btn = QPushButton("Открыть папку")
        self.open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_dir_btn.clicked.connect(self._open_screenshots_folder)
        dir_row.addWidget(self.open_dir_btn)
        bc.addLayout(dir_row)

        root.addWidget(beh_card)

        # 3. Collapsible Global Hotkeys & Tray section
        self.hotkeys_section = CollapsibleSection("Горячие клавиши и работа в фоне (трей)", expanded=False)
        hk_form = QFormLayout()
        hk_form.setContentsMargins(0, 0, 0, 0)
        hk_form.setSpacing(8)
        hk_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        area_hk_row = QHBoxLayout()
        area_hk_row.setSpacing(8)
        self.area_hk_combo = QComboBox()
        self.area_hk_combo.setMinimumWidth(190)
        for key, label, _m, _v in AREA_HOTKEY_PRESETS:
            self.area_hk_combo.addItem(label, key)
        self.area_hk_combo.currentIndexChanged.connect(self._on_hotkey_combo_changed)
        area_hk_row.addWidget(self.area_hk_combo)
        self.area_hk_status = QLabel("")
        self.area_hk_status.setObjectName("MutedLabel")
        area_hk_row.addWidget(self.area_hk_status)
        area_hk_row.addStretch()
        hk_form.addRow("Скриншот области:", area_hk_row)

        full_hk_row = QHBoxLayout()
        full_hk_row.setSpacing(8)
        self.full_hk_combo = QComboBox()
        self.full_hk_combo.setMinimumWidth(190)
        for key, label, _m, _v in FULL_HOTKEY_PRESETS:
            self.full_hk_combo.addItem(label, key)
        self.full_hk_combo.currentIndexChanged.connect(self._on_hotkey_combo_changed)
        full_hk_row.addWidget(self.full_hk_combo)
        self.full_hk_status = QLabel("")
        self.full_hk_status.setObjectName("MutedLabel")
        full_hk_row.addWidget(self.full_hk_status)
        full_hk_row.addStretch()
        hk_form.addRow("Скриншот всего экрана:", full_hk_row)

        self.hotkeys_section.content_layout.addLayout(hk_form)

        self.tray_on_close_chk = QCheckBox(
            "Сворачивать в трей при закрытии окна (чтобы горячие клавиши работали всегда)"
        )
        self.tray_on_close_chk.stateChanged.connect(self._save_current_settings)
        self.hotkeys_section.content_layout.addWidget(self.tray_on_close_chk)

        root.addWidget(self.hotkeys_section)

        # 4. Session History Card
        hist_card = make_card()
        hc = QVBoxLayout(hist_card)
        hc.setContentsMargins(14, 12, 14, 12)
        hc.setSpacing(8)

        hist_head = QHBoxLayout()
        self.history_title = QLabel("Последние скриншоты (0)")
        self.history_title.setObjectName("SectionTitle")
        hist_head.addWidget(self.history_title)
        hist_head.addStretch()

        self.clear_history_btn = QPushButton("Очистить ленту")
        self.clear_history_btn.setObjectName("SmallButton")
        self.clear_history_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_history_btn.clicked.connect(self._clear_history)
        hist_head.addWidget(self.clear_history_btn)
        hc.addLayout(hist_head)

        self.history_container = QWidget()
        self.history_container.setStyleSheet("background: transparent;")
        self.history_layout = QVBoxLayout(self.history_container)
        self.history_layout.setContentsMargins(0, 0, 0, 0)
        self.history_layout.setSpacing(8)
        hc.addWidget(self.history_container)

        root.addWidget(hist_card)
        root.addStretch(1)

    def _load_from_settings(self) -> None:
        self._loading = True
        try:
            d_idx = self.delay_combo.findData(self.settings.shot_delay_sec)
            if d_idx >= 0:
                self.delay_combo.setCurrentIndex(d_idx)
            self.hide_window_chk.setChecked(self.settings.shot_hide_window)
            self.after_segmented.set_value(self.settings.shot_after_capture, emit=False)
            self.auto_save_chk.setChecked(self.settings.shot_auto_save)
            self.output_dir_edit.setText(self.settings.shot_output_dir)

            a_idx = self.area_hk_combo.findData(self.settings.shot_hotkey_area)
            if a_idx >= 0:
                self.area_hk_combo.setCurrentIndex(a_idx)
            f_idx = self.full_hk_combo.findData(self.settings.shot_hotkey_full)
            if f_idx >= 0:
                self.full_hk_combo.setCurrentIndex(f_idx)
            self.tray_on_close_chk.setChecked(self.settings.shot_tray_on_close)
        finally:
            self._loading = False

    def _save_current_settings(self) -> None:
        if self._loading:
            return
        self.settings.shot_delay_sec = int(self.delay_combo.currentData())
        self.settings.shot_hide_window = self.hide_window_chk.isChecked()
        self.settings.shot_after_capture = self.after_segmented.value()
        self.settings.shot_auto_save = self.auto_save_chk.isChecked()
        self.settings.shot_output_dir = self.output_dir_edit.text().strip()
        self.settings.shot_hotkey_area = str(self.area_hk_combo.currentData())
        self.settings.shot_hotkey_full = str(self.full_hk_combo.currentData())
        self.settings.shot_tray_on_close = self.tray_on_close_chk.isChecked()
        save_settings(self.settings)

    def _on_hotkey_combo_changed(self) -> None:
        if self._loading:
            return
        self._save_current_settings()
        self._refresh_button_labels()
        self.hotkeys_changed.emit()

    def _refresh_button_labels(self) -> None:
        area_hk = get_hotkey_label(self.settings.shot_hotkey_area)
        full_hk = get_hotkey_label(self.settings.shot_hotkey_full)
        self.area_btn.setText(f"✂  Выделить область ({area_hk})" if area_hk else "✂  Выделить область")
        self.full_btn.setText(f"🖥  Весь экран ({full_hk})" if full_hk else "🖥  Весь экран")

    def set_hotkey_status(self, area_ok: bool, area_text: str, full_ok: bool, full_text: str) -> None:
        self.area_hk_status.setText(f"✓ {area_text}" if area_ok else f"⚠ {area_text}")
        self.full_hk_status.setText(f"✓ {full_text}" if full_ok else f"⚠ {full_text}")

    def _set_banner(self, text: str, kind: str = "normal") -> None:
        names = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.status_banner.setText(text)
        self.status_banner.setObjectName(names.get(kind, "BannerNormal"))
        self.status_banner.style().unpolish(self.status_banner)
        self.status_banner.style().polish(self.status_banner)

    def _choose_output_dir(self) -> None:
        start = self.output_dir_edit.text().strip() or self.settings.shot_output_dir
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку для сохранения скриншотов", start)
        if chosen:
            self.output_dir_edit.setText(chosen)
            self._save_current_settings()

    def _open_screenshots_folder(self) -> None:
        folder = Path(self.output_dir_edit.text().strip())
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        if safe_is_dir(folder):
            open_in_explorer(folder)

    # ---------- Capture Pipeline ----------
    def trigger_capture(self, mode: str, from_ui: bool = False) -> None:
        """Start area, active-screen, or all-screens capture cleanly."""
        if self._active_capture is not None:
            return

        # Close any previous toast so it never appears inside the new screenshot
        if self._active_toast is not None:
            try:
                self._active_toast.close()
            except Exception:
                pass
            self._active_toast = None

        delay_ms = 0
        self._hid_window_for_capture = False

        if from_ui:
            if self.settings.shot_hide_window:
                self._hid_window_for_capture = True
                self.hide_main_window_requested.emit()
                delay_ms = 230
            delay_ms += int(self.settings.shot_delay_sec) * 1000

        if delay_ms > 0:
            QTimer.singleShot(delay_ms, lambda m=mode: self._execute_capture(m))
        else:
            # Tiny 20ms yield lets Qt finish closing any toast before grabbing pixels
            QTimer.singleShot(20, lambda m=mode: self._execute_capture(m))

    def _execute_capture(self, mode: str) -> None:
        if mode == "area":
            cap = MultiScreenAreaCapture(theme_name=self.settings.ui_theme)
            cap.captured.connect(self._on_captured)
            cap.cancelled.connect(self._on_capture_cancelled)
            self._active_capture = cap
            cap.start()
        elif mode == "all":
            pm, screen = capture_all_screens()
            self._on_captured(pm, screen)
        else:
            pm, screen = capture_active_screen()
            self._on_captured(pm, screen)

    def _on_capture_cancelled(self) -> None:
        self._active_capture = None
        if self._hid_window_for_capture:
            self._hid_window_for_capture = False
            self.restore_main_window_requested.emit()

    def _on_captured(self, pixmap: QPixmap, screen: QScreen) -> None:
        self._active_capture = None
        if pixmap.isNull():
            return

        # 1. Instant clipboard copy (< 15ms) — Ctrl+V works immediately!
        copy_pixmap_to_clipboard(pixmap)

        # 2. Optional auto-save (OFF by default per user request!)
        saved_path = ""
        if self.settings.shot_auto_save:
            try:
                saved_path = str(save_pixmap_to_folder(pixmap, self.settings.shot_output_dir, ext="png"))
            except Exception as exc:
                self._set_banner(f"Скопировано в буфер, но не удалось сохранить файл: {exc}", "warning")

        # 3. Record in session history
        rec = ScreenshotRecord(
            record_id=self._next_record_id,
            pixmap=pixmap,
            created_at=datetime.now().strftime("%H:%M:%S"),
            saved_path=saved_path,
        )
        self._next_record_id += 1
        self._records.insert(0, rec)
        if len(self._records) > 12:
            self._records.pop()
        self._render_history()

        status_msg = (
            f"Скриншот {pixmap.width()} × {pixmap.height()} px скопирован в буфер и сохранён."
            if saved_path
            else f"Скриншот {pixmap.width()} × {pixmap.height()} px скопирован в буфер (можно сразу вставить Ctrl+V)."
        )
        self._set_banner(status_msg, "success")

        # 4. Show instant bottom-right Legato toast OR open editor immediately
        if self.settings.shot_after_capture == "editor":
            self.open_editor_for_record(rec)
        else:
            self._show_toast_for_record(rec, screen)

    def _show_toast_for_record(self, rec: ScreenshotRecord, screen: Optional[QScreen] = None) -> None:
        if self._active_toast is not None:
            try:
                self._active_toast.close()
            except Exception:
                pass
            self._active_toast = None

        toast = ScreenshotToast(
            pixmap=rec.pixmap,
            output_dir=self.settings.shot_output_dir,
            theme_name=self.settings.ui_theme,
            saved_path=rec.saved_path,
        )
        toast.edit_requested.connect(lambda _pm, _sp, r=rec: self.open_editor_for_record(r))
        toast.saved_to_disk.connect(lambda path, pm, r=rec: self._on_record_updated(r, pm, path))
        toast.destroyed.connect(self._on_toast_destroyed)
        self._active_toast = toast
        toast.show_on_screen(screen)

    def _on_toast_destroyed(self) -> None:
        self._active_toast = None

    def open_editor_for_record(self, rec: ScreenshotRecord) -> ScreenshotEditorWindow:
        editor = ScreenshotEditorWindow(
            pixmap=rec.pixmap,
            output_dir=self.settings.shot_output_dir,
            theme_name=self.settings.ui_theme,
            saved_path=rec.saved_path,
            parent=None,
        )
        editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        editor.screenshot_saved.connect(lambda path, pm, r=rec: self._on_record_updated(r, pm, path))
        editor.screenshot_copied.connect(lambda pm, r=rec: self._on_record_updated(r, pm, r.saved_path))
        editor.destroyed.connect(lambda _obj=None, e=editor: self._on_editor_closed(e))
        self._open_editors.append(editor)
        editor.show()
        editor.raise_()
        editor.activateWindow()
        return editor

    def _on_editor_closed(self, editor: ScreenshotEditorWindow) -> None:
        self._open_editors = [e for e in self._open_editors if e is not editor]

    def _on_record_updated(self, rec: ScreenshotRecord, pixmap: QPixmap, saved_path: str) -> None:
        rec.pixmap = pixmap
        if saved_path:
            rec.saved_path = saved_path
        self._render_history()

    def _save_record_now(self, rec: ScreenshotRecord) -> None:
        if safe_is_file(rec.saved_path):
            open_in_explorer(rec.saved_path, select_file=True)
            return
        try:
            saved = save_pixmap_to_folder(rec.pixmap, self.settings.shot_output_dir, ext="png")
            rec.saved_path = str(saved)
            self._set_banner(f"Сохранено: {saved.name}", "success")
            self._render_history()
        except Exception as exc:
            self._set_banner(f"Ошибка сохранения: {exc}", "error")

    def _copy_record_now(self, rec: ScreenshotRecord) -> None:
        copy_pixmap_to_clipboard(rec.pixmap)
        self._set_banner("Скриншот снова скопирован в буфер обмена (Ctrl+V).", "success")

    def _clear_history(self) -> None:
        self._records.clear()
        self._render_history()

    def _render_history(self) -> None:
        while self.history_layout.count():
            child = self.history_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

        self.history_title.setText(f"Последние скриншоты ({len(self._records)})")
        self.clear_history_btn.setEnabled(bool(self._records))

        if not self._records:
            empty = QLabel(
                "Скриншотов пока нет. Нажмите «Выделить область» или горячую клавишу — "
                "они появятся здесь для быстрого редактирования и повторного копирования."
            )
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(12, 16, 12, 16)
            self.history_layout.addWidget(empty)
            return

        for rec in self._records:
            row_card = QFrame()
            row_card.setObjectName("Card")
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(10, 8, 10, 8)
            rl.setSpacing(10)

            thumb = QLabel()
            thumb.setFixedSize(96, 54)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setPixmap(
                rec.pixmap.scaled(
                    92,
                    50,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            rl.addWidget(thumb)

            info_v = QVBoxLayout()
            info_v.setSpacing(2)
            top_txt = QLabel(f"{rec.created_at}  •  {rec.pixmap.width()} × {rec.pixmap.height()} px")
            top_txt.setObjectName("SectionTitle")
            info_v.addWidget(top_txt)

            sub_txt = QLabel(
                f"Сохранён: {Path(rec.saved_path).name}"
                if rec.saved_path
                else "Только в буфере (не сохранён на диск)"
            )
            sub_txt.setObjectName("MutedLabel")
            info_v.addWidget(sub_txt)
            rl.addLayout(info_v, stretch=1)

            edit_btn = QPushButton("Редактировать")
            edit_btn.setObjectName("SoftButton")
            edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            edit_btn.clicked.connect(lambda _c=False, r=rec: self.open_editor_for_record(r))
            rl.addWidget(edit_btn)

            copy_btn = QPushButton("Копия")
            copy_btn.setObjectName("SmallButton")
            copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            copy_btn.clicked.connect(lambda _c=False, r=rec: self._copy_record_now(r))
            rl.addWidget(copy_btn)

            save_btn = QPushButton("В папке" if rec.saved_path else "Сохранить")
            save_btn.setObjectName("SmallButton")
            save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            save_btn.clicked.connect(lambda _c=False, r=rec: self._save_record_now(r))
            rl.addWidget(save_btn)

            self.history_layout.addWidget(row_card)

    def apply_theme(self, theme_name: str) -> None:
        for editor in list(self._open_editors):
            try:
                editor.apply_theme(theme_name)
            except Exception:
                pass

    def close_aux_windows(self) -> None:
        if self._active_toast is not None:
            try:
                self._active_toast.close()
            except Exception:
                pass
            self._active_toast = None
        for editor in list(self._open_editors):
            try:
                editor.close()
            except Exception:
                pass
        self._open_editors.clear()
