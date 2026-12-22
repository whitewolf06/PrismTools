"""Screenshots workspace: clean capture actions + visual Screenshot Library (session + disk)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImageReader, QMouseEvent, QPixmap, QScreen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import AppSettings, ensure_and_open_dir, open_in_explorer, safe_is_dir, safe_is_file, save_settings
from .hotkeys import get_hotkey_label
from .tool_controls import CaptureBar, FileLabel, icon_action, remove_action
from .i18n import tr
from .screenshot_capture import (
    MultiScreenAreaCapture,
    ScreenshotToast,
    capture_active_screen,
    capture_all_screens,
    copy_pixmap_to_clipboard,
    save_pixmap_to_folder,
)
from .screenshot_editor import ScreenshotEditorWindow
from .styles import SegmentedControl, get_theme, make_card
from .toast import show_toast

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
MAX_DISK_CARDS = 48


@dataclass
class _ShotSource:
    """A session history entry can keep this path without retaining the full pixmap."""
    saved_path: str


@dataclass
class ScreenshotRecord:
    record_id: int
    pixmap: QPixmap
    created_at: str
    source: _ShotSource

    @property
    def saved_path(self) -> str:
        return self.source.saved_path

    @saved_path.setter
    def saved_path(self, value: str) -> None:
        self.source.saved_path = value


@dataclass
class _DiskShotItem:
    path: Path
    mtime: float
    width: int
    height: int
    thumb: QPixmap


class _ClickableThumb(QLabel):
    clicked = Signal()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)



def _load_disk_thumbnail(path: Path, box_w: int = 340, box_h: int = 140) -> Optional[_DiskShotItem]:
    """Read image metadata and scaled thumbnail cleanly without keeping full-res decoded bitmap in RAM."""
    try:
        st = path.stat()
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        orig_sz = reader.size()
        if orig_sz.isValid() and orig_sz.width() > 0 and orig_sz.height() > 0:
            scaled_sz = orig_sz.scaled(QSize(box_w, box_h), Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(scaled_sz)
            w, h = orig_sz.width(), orig_sz.height()
        else:
            w, h = 0, 0
        img = reader.read()
        if img.isNull():
            return None
        if w == 0 or h == 0:
            w, h = img.width(), img.height()
        pm = QPixmap.fromImage(img)
        if pm.width() > box_w or pm.height() > box_h:
            pm = pm.scaled(
                box_w,
                box_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        return _DiskShotItem(path=path, mtime=st.st_mtime, width=w, height=h, thumb=pm)
    except OSError:
        return None


class ScreenshotTab(QWidget):
    """Focused Screenshots tool with quick capture bar, custom toast, editor, and Screenshot Library."""

    open_settings_requested = Signal(str)  # section key ("shots")
    hide_main_window_requested = Signal()
    restore_main_window_requested = Signal()
    library_changed = Signal(int)  # total items count
    media_created = Signal(str, str)  # category, file_path
    activity_logged = Signal(str, str, str, str, object)  # icon, title, tool, meta, callback

    def __init__(
        self,
        settings: AppSettings,
        parent: Optional[QWidget] = None,
        defer_library: bool = False,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self._records: list[ScreenshotRecord] = []
        self._disk_items: list[_DiskShotItem] = []
        # Thumbnail cache keyed by normalized path -> (mtime, size_bytes, _DiskShotItem)
        self._thumb_cache: dict[str, tuple[float, int, _DiskShotItem]] = {}
        self._library_loaded: bool = False
        self._next_record_id = 1
        self._last_grid_cols = 0
        self._active_capture: Optional[MultiScreenAreaCapture] = None
        self._active_toast: Optional[ScreenshotToast] = None
        self._open_editors: list[ScreenshotEditorWindow] = []
        self._hid_window_for_capture = False

        self._build_ui()
        self.sync_from_settings()
        if not defer_library:
            self.reload_library()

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
        root.setSpacing(14)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        self.capture_bar = CaptureBar(
            lambda mode: self.trigger_capture(mode, from_ui=True),
            self.open_screenshots_folder, lambda: self.open_settings_requested.emit("shots"))
        root.addWidget(self.capture_bar)
        self.area_btn = self.capture_bar.area
        self.full_btn = self.capture_bar.full
        self.all_screens_btn = self.capture_bar.all_screens
        self.all_screens_btn.setVisible(len(QGuiApplication.screens()) > 1)
        self.open_dir_btn = self.capture_bar.folder
        self.hk_pill = self.capture_bar.hotkey
        self.status_banner = QLabel()
        self.status_banner.setWordWrap(True)
        root.addWidget(self.status_banner)
        self.status_banner.hide()

        lib_head = QHBoxLayout()
        lib_head.setSpacing(6)
        self.library_title = QLabel("Библиотека скриншотов (0)")
        self.library_title.setObjectName("DropTitle")
        lib_head.addWidget(self.library_title)
        lib_head.addStretch()

        self.view_mode_seg = SegmentedControl(
            [("list", "Список"), ("grid", "Плитка"), ("large", "Крупно")]
        )
        self.view_mode_seg.setToolTip("Режим отображения библиотеки скриншотов")
        self.view_mode_seg.changed.connect(self._on_view_mode_changed)
        lib_head.addWidget(self.view_mode_seg)

        self.refresh_btn = icon_action("Пересканировать папку скриншотов", "refresh", self.reload_library)
        lib_head.addWidget(self.refresh_btn)
        self.clear_session_btn = icon_action(
            "Очистить временные скриншоты из памяти (файлы на диске не удаляются)",
            "clear", self._clear_unsaved_session)
        lib_head.addWidget(self.clear_session_btn)
        self.clear_session_btn.hide()
        root.addLayout(lib_head)

        self.grid_host = QWidget()
        self.grid_host.setStyleSheet("background: transparent;")
        self.grid_layout = QGridLayout(self.grid_host)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setHorizontalSpacing(12)
        self.grid_layout.setVerticalSpacing(12)
        root.addWidget(self.grid_host)
        self._viewport = scroll.viewport()
        self._viewport.installEventFilter(self)

        root.addStretch(1)

    # ---------- Sync & Settings ----------
    def sync_from_settings(self) -> None:
        mode = self.settings.shot_view_mode if self.settings.shot_view_mode in ("list", "grid", "large") else "grid"
        self.view_mode_seg.set_value(mode, emit=False)
        area_hk = get_hotkey_label(self.settings.shot_hotkey_area)
        full_hk = get_hotkey_label(self.settings.shot_hotkey_full)
        self.area_btn.setToolTip(f"Скриншот области ({area_hk})" if area_hk else "Скриншот области")
        self.full_btn.setToolTip(f"Весь экран ({full_hk})" if full_hk else "Весь экран")
        if area_hk:
            self.hk_pill.setText(area_hk)
            self.hk_pill.setToolTip(
                f"Область: {area_hk}" + (f"  •  Весь экран: {full_hk}" if full_hk else "")
            )
            self.hk_pill.setVisible(True)
        else:
            self.hk_pill.setVisible(False)

        self.open_dir_btn.setToolTip(self.settings.get_shots_dir())

    def open_screenshots_folder(self) -> None:
        folder = self.settings.get_shots_dir()
        if not ensure_and_open_dir(folder):
            self._set_banner("Папка недоступна", "warning")
            self.status_banner.setToolTip(folder)
        else:
            self._clear_path_warning()

    def _set_banner(self, text: str, kind: str = "normal") -> None:
        names = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.status_banner.setToolTip("")
        self.status_banner.setText(text)
        self.status_banner.setVisible(bool(text))
        self.status_banner.setObjectName(names.get(kind, "BannerNormal"))
        self.status_banner.style().unpolish(self.status_banner)
        self.status_banner.style().polish(self.status_banner)

    def _clear_path_warning(self) -> None:
        if self.status_banner.toolTip():
            self._set_banner("")

    def _check_disk_file(self, path: Path) -> bool:
        if safe_is_file(path):
            self._clear_path_warning()
            return True
        self._set_banner("Файл скриншота не найден на диске.", "warning")
        self.status_banner.setToolTip(str(path))
        self.reload_library()
        return False

    def _reveal_disk_file(self, path: Path) -> None:
        if self._check_disk_file(path) and not open_in_explorer(path, select_file=True):
            self._set_banner("Папка недоступна", "warning")
            self.status_banner.setToolTip(str(path.parent))

    # ---------- Capture Pipeline ----------
    def trigger_capture(self, mode: str, from_ui: bool = False) -> None:
        """Start area, active-screen, or all-screens capture cleanly."""
        if self._active_capture is not None:
            return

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
            QTimer.singleShot(20, lambda m=mode: self._execute_capture(m))

    def _execute_capture(self, mode: str) -> None:
        if mode == "area":
            cap = MultiScreenAreaCapture(
                theme_name=self.settings.ui_theme,
                accent_name=self.settings.ui_accent,
            )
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

        # 1. Instant clipboard copy (< 15ms)
        copy_pixmap_to_clipboard(pixmap)

        # 2. Optional auto-save (OFF by default per user preference)
        saved_path = ""
        if self.settings.shot_auto_save:
            try:
                saved = save_pixmap_to_folder(
                    pixmap,
                    self.settings.get_shots_dir(),
                    ext=self.settings.shot_format,
                    naming=self.settings.shot_naming,
                )
                saved_path = str(saved)
                self.media_created.emit("shots", saved_path)
            except Exception as exc:
                self._set_banner(f"Скопировано в буфер, но не удалось сохранить файл: {exc}", "warning")

        # 3. Record in session memory
        rec = ScreenshotRecord(
            record_id=self._next_record_id,
            pixmap=pixmap,
            created_at=datetime.now().strftime("%H:%M:%S"),
            source=_ShotSource(saved_path),
        )
        self._next_record_id += 1
        self._records.insert(0, rec)
        if len(self._records) > 12:
            self._records.pop()

        if saved_path or not self._library_loaded:
            self._scan_disk_folder()
        self._render_library()

        status_msg = (
            f"Скриншот {pixmap.width()} × {pixmap.height()} px скопирован в буфер и сохранён."
            if saved_path
            else f"Скриншот {pixmap.width()} × {pixmap.height()} px скопирован в буфер (можно сразу вставить Ctrl+V)."
        )
        self._set_banner(status_msg, "success")

        self.activity_logged.emit(
            "✂",
            Path(saved_path).name if saved_path else f"Скриншот {pixmap.width()}×{pixmap.height()}",
            "Скриншоты",
            "Сохранён" if saved_path else "В буфере",
            lambda source=rec.source: self._open_history_shot(source),
        )

        # 4. Show instant floating toast OR open editor directly
        if self.settings.shot_after_capture == "editor":
            self.open_editor_for_record(rec)
        else:
            self._show_toast_for_record(rec, screen)

    def _open_history_shot(self, source: _ShotSource) -> None:
        for rec in self._records:
            if rec.source is source:
                self.open_editor_for_record(rec)
                return
        if source.saved_path and safe_is_file(source.saved_path):
            self.open_editor_for_disk_file(Path(source.saved_path))
        else:
            show_toast("Снимок больше недоступен", kind="warning")

    def _show_toast_for_record(self, rec: ScreenshotRecord, screen: Optional[QScreen] = None) -> None:
        if self._active_toast is not None:
            try:
                self._active_toast.close()
            except Exception:
                pass
            self._active_toast = None

        toast = ScreenshotToast(
            pixmap=rec.pixmap,
            output_dir=self.settings.get_shots_dir(),
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
            file_format=self.settings.shot_format,
            naming=self.settings.shot_naming,
            saved_path=rec.saved_path,
        )
        toast.edit_requested.connect(lambda _pm, _sp, r=rec: self.open_editor_for_record(r))
        toast.saved_to_disk.connect(lambda path, pm, r=rec: self._on_record_updated(r, pm, path))
        toast.destroyed.connect(self._on_toast_destroyed)
        self._active_toast = toast
        toast.show_on_screen(screen)

    def _on_toast_destroyed(self) -> None:
        self._active_toast = None

    # ---------- Editor Launching ----------
    def open_editor_for_record(self, rec: ScreenshotRecord) -> ScreenshotEditorWindow:
        editor = ScreenshotEditorWindow(
            pixmap=rec.pixmap,
            output_dir=self.settings.get_shots_dir(),
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
            file_format=self.settings.shot_format,
            naming=self.settings.shot_naming,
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

    def open_editor_for_disk_file(self, file_path: Path) -> Optional[ScreenshotEditorWindow]:
        if not self._check_disk_file(file_path):
            return None
        pm = QPixmap(str(file_path))
        if pm.isNull():
            self._set_banner(f"Не удалось открыть изображение: {file_path.name}", "error")
            return None

        editor = ScreenshotEditorWindow(
            pixmap=pm,
            output_dir=self.settings.get_shots_dir(),
            theme_name=self.settings.ui_theme,
            accent_name=self.settings.ui_accent,
            file_format=self.settings.shot_format,
            naming=self.settings.shot_naming,
            saved_path=str(file_path),
            parent=None,
        )
        editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        editor.screenshot_saved.connect(lambda _p, _pm: self.reload_library())
        editor.destroyed.connect(lambda _obj=None, e=editor: self._on_editor_closed(e))
        self._open_editors.append(editor)
        editor.show()
        editor.raise_()
        editor.activateWindow()
        return editor

    def edit_latest_screenshot(self) -> None:
        if self._records:
            self.open_editor_for_record(self._records[0])
            return
        # Other processes can save or move files after the library was first shown.
        _, newest = self._quick_disk_stats()
        if newest is not None:
            self.open_editor_for_disk_file(newest)
        else:
            self.reload_library()
            show_toast("Снимков пока нет", kind="info")

    def _quick_disk_stats(self) -> tuple[int, Optional[Path]]:
        """Ultra-fast (< 0.5ms) screenshot count and newest path via os.scandir() without decoding thumbnails."""
        folder_str = self.settings.get_shots_dir()
        if not safe_is_dir(folder_str):
            return 0, None
        seen_session: set[str] = set()
        for rec in self._records:
            if rec.saved_path:
                seen_session.add(os.path.normcase(os.path.normpath(rec.saved_path)))
        count = 0
        newest_mtime = -1.0
        newest_path: Optional[Path] = None
        try:
            with os.scandir(folder_str) as it:
                for entry in it:
                    try:
                        if not entry.is_file(follow_symlinks=True):
                            continue
                        _, ext = os.path.splitext(entry.name)
                        if ext.lower() not in IMAGE_EXTENSIONS:
                            continue
                        norm = os.path.normcase(os.path.normpath(entry.path))
                        if norm not in seen_session:
                            count += 1
                        st = entry.stat(follow_symlinks=True)
                        if st.st_mtime > newest_mtime:
                            newest_mtime = st.st_mtime
                            newest_path = Path(entry.path)
                    except OSError:
                        continue
        except OSError:
            return 0, None
        return min(count, MAX_DISK_CARDS), newest_path

    def get_latest_shot_summary(self) -> tuple[str, bool, int]:
        """Return (status_line, has_any_shot, total_library_count) for TrayPopover."""
        disk_cnt, newest = self._quick_disk_stats()
        total = len(self._records) + disk_cnt
        if self._records:
            rec = self._records[0]
            where = "сохранён" if safe_is_file(rec.saved_path) else "в буфере"
            return f"Последний скрин ({where}) · {rec.pixmap.width()}×{rec.pixmap.height()}", True, total
        if newest is not None:
            sz = QImageReader(str(newest)).size()
            if sz.isValid() and sz.width() > 0 and sz.height() > 0:
                return f"Последний скрин · {sz.width()}×{sz.height()}", True, total
            return f"Последний скрин · {newest.name}", True, total
        return "", False, total

    def _on_editor_closed(self, editor: ScreenshotEditorWindow) -> None:
        self._open_editors = [e for e in self._open_editors if e is not editor]

    def _on_record_updated(self, rec: ScreenshotRecord, pixmap: QPixmap, saved_path: str) -> None:
        rec.pixmap = pixmap
        if saved_path:
            rec.saved_path = saved_path
            self.media_created.emit("shots", saved_path)
            self._scan_disk_folder()
        self._render_library()

    # ---------- Record & Disk Actions ----------
    def _save_record_now(self, rec: ScreenshotRecord) -> None:
        if safe_is_file(rec.saved_path):
            self._reveal_disk_file(Path(rec.saved_path))
            return
        try:
            saved = save_pixmap_to_folder(
                rec.pixmap,
                self.settings.get_shots_dir(),
                ext=self.settings.shot_format,
                naming=self.settings.shot_naming,
            )
            rec.saved_path = str(saved)
            self._set_banner(f"Сохранено: {saved.name}", "success")
            show_toast(
                "Скриншот сохранён",
                saved.name,
                kind="success",
                action_label="В папку",
                on_action=lambda fp=rec.saved_path: open_in_explorer(fp, select_file=True),
            )
            self.media_created.emit("shots", rec.saved_path)
            self._scan_disk_folder()
            self._render_library()
        except Exception as exc:
            self._set_banner(f"Ошибка сохранения: {exc}", "error")
            show_toast("Ошибка сохранения скриншота", str(exc), kind="error")

    def _copy_record_now(self, rec: ScreenshotRecord) -> None:
        copy_pixmap_to_clipboard(rec.pixmap)
        self._set_banner("Скриншот скопирован в буфер обмена (Ctrl+V).", "success")
        show_toast("Скопировано в буфер", "Вставьте через Ctrl+V", kind="success", duration_ms=2200)

    def _remove_record(self, rec: ScreenshotRecord) -> None:
        self._records = [r for r in self._records if r.record_id != rec.record_id]
        self._render_library()

    def _copy_disk_file(self, path: Path) -> None:
        if not self._check_disk_file(path):
            return
        pm = QPixmap(str(path))
        if not pm.isNull():
            copy_pixmap_to_clipboard(pm)
            self._set_banner(f"Скопировано в буфер: {path.name}", "success")
            show_toast("Скопировано в буфер", path.name, kind="success", duration_ms=2200)

    def _delete_disk_file(self, path: Path) -> None:
        if not self._check_disk_file(path):
            return
        reply = QMessageBox.question(
            self,
            "Удалить скриншот?",
            f"Удалить файл с диска?\n{path.name}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            path.unlink(missing_ok=True)
            # Detach saved_path from any matching session record too
            norm = str(path.resolve()).lower()
            for rec in self._records:
                if rec.saved_path:
                    try:
                        if str(Path(rec.saved_path).resolve()).lower() == norm:
                            rec.saved_path = ""
                    except OSError:
                        pass
            self._set_banner(f"Удалён файл: {path.name}", "normal")
        except OSError as exc:
            self._set_banner(f"Не удалось удалить файл: {exc}", "error")
        self.reload_library()

    def _clear_unsaved_session(self) -> None:
        self._records = [r for r in self._records if r.saved_path]
        self._render_library()

    # ---------- Library Scanning & Rendering ----------
    def ensure_library_loaded(self) -> None:
        if not self._library_loaded:
            self.reload_library()

    def reload_library(self) -> None:
        self._scan_disk_folder()
        self._render_library()

    def _scan_disk_folder(self) -> None:
        self._library_loaded = True
        self._disk_items.clear()
        folder_str = self.settings.get_shots_dir()
        if not safe_is_dir(folder_str):
            self._thumb_cache.clear()
            return
        try:
            candidates: list[tuple[float, int, str]] = []
            with os.scandir(folder_str) as it:
                for entry in it:
                    try:
                        if not entry.is_file(follow_symlinks=True):
                            continue
                        _, ext = os.path.splitext(entry.name)
                        if ext.lower() not in IMAGE_EXTENSIONS:
                            continue
                        st = entry.stat(follow_symlinks=True)
                        candidates.append((st.st_mtime, st.st_size, entry.path))
                    except OSError:
                        continue
            candidates.sort(key=lambda triple: triple[0], reverse=True)
            top_candidates = candidates[:MAX_DISK_CARDS]
            active_keys: set[str] = set()
            for mtime, size_bytes, full_path in top_candidates:
                norm_key = os.path.normcase(os.path.normpath(full_path))
                active_keys.add(norm_key)
                cached = self._thumb_cache.get(norm_key)
                if cached is not None and cached[0] == mtime and cached[1] == size_bytes:
                    self._disk_items.append(cached[2])
                    continue
                item = _load_disk_thumbnail(Path(full_path))
                if item is not None:
                    self._thumb_cache[norm_key] = (mtime, size_bytes, item)
                    self._disk_items.append(item)

            # Prune removed or evicted entries so thumbnail cache stays bounded
            if len(self._thumb_cache) > MAX_DISK_CARDS:
                for stale_key in list(self._thumb_cache.keys()):
                    if stale_key not in active_keys:
                        self._thumb_cache.pop(stale_key, None)
        except OSError:
            pass

    def _merged_library_items(self) -> list[tuple[str, object]]:
        """Return deduplicated list of ('session', ScreenshotRecord) + ('disk', _DiskShotItem)."""
        items: list[tuple[str, object]] = []
        seen_paths: set[str] = set()

        for rec in self._records:
            items.append(("session", rec))
            if rec.saved_path:
                try:
                    seen_paths.add(str(Path(rec.saved_path).resolve()).lower())
                except OSError:
                    seen_paths.add(rec.saved_path.lower())

        for d_item in self._disk_items:
            try:
                norm = str(d_item.path.resolve()).lower()
            except OSError:
                norm = str(d_item.path).lower()
            if norm not in seen_paths:
                items.append(("disk", d_item))

        return items

    def _total_library_count(self) -> int:
        return len(self._merged_library_items())

    def _on_view_mode_changed(self, mode: str) -> None:
        if mode not in ("list", "grid", "large"):
            mode = "grid"
        self.settings.shot_view_mode = mode
        self.view_mode_seg.set_value(mode)
        save_settings(self.settings)
        self._render_library()

    def _render_library(self) -> None:
        self.grid_host.setUpdatesEnabled(False)
        try:
            while self.grid_layout.count():
                child = self.grid_layout.takeAt(0)
                w = child.widget()
                if w is not None:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()

            self._last_grid_cols = 0
            for col in range(4):
                self.grid_layout.setColumnStretch(col, 0)
            merged = self._merged_library_items()
            total = len(merged)
            self.library_title.setText(f"Библиотека скриншотов ({total})")
            has_unsaved = any(not r.saved_path for r in self._records)
            self.clear_session_btn.setVisible(has_unsaved)
            self.library_changed.emit(total)

            if not merged:
                empty_card = make_card()
                el = QVBoxLayout(empty_card)
                el.setContentsMargins(20, 26, 20, 26)
                el.setSpacing(6)
                title = QLabel("Библиотека скриншотов пока пуста")
                title.setObjectName("MutedLabel")
                title.setAlignment(Qt.AlignmentFlag.AlignCenter)
                el.addWidget(title)
                self.grid_layout.addWidget(empty_card, 0, 0)
                self.grid_layout.setColumnStretch(0, 1)
                return

            mode = self.view_mode_seg.value()
            for idx, (kind, payload) in enumerate(merged):
                build = self._build_session_card if kind == "session" else self._build_disk_card
                self.grid_layout.addWidget(build(payload, mode=mode), idx, 0)
            self._reflow_cards()
        finally:
            self.grid_host.setUpdatesEnabled(True)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.Resize and watched is getattr(self, "_viewport", None)
                and self._last_grid_cols):
            self._reflow_cards()
        return super().eventFilter(watched, event)

    def _reflow_cards(self):
        mode = self.view_mode_seg.value()
        available = self._viewport.width() - 36
        cell = 330 if mode == "large" else 214
        cols = 1 if mode == "list" else max(1, min(4, (available + 10) // (cell + 10)))
        if cols == self._last_grid_cols:
            return
        self._last_grid_cols = cols
        grid = self.grid_layout
        grid.setSpacing(6 if mode == "list" else 10)
        # Keep pixmaps and action callbacks intact when crossing a column breakpoint.
        cards = [grid.takeAt(0).widget() for _ in range(grid.count())]
        for col in range(4):
            grid.setColumnStretch(col, int(col < cols))
        for index, card in enumerate(cards):
            grid.addWidget(card, *divmod(index, cols))
        self.grid_host.updateGeometry()

    def _build_card_shell(
        self,
        thumb_pm: QPixmap,
        title: str,
        subtitle: str,
        badge_text: str,
        on_open_editor,
        on_copy,
        save_label: str,
        on_save_or_reveal,
        on_remove,
        remove_tooltip: str,
        mode: str = "grid",
    ) -> QFrame:
        t = get_theme(self.settings.ui_theme, self.settings.ui_accent)
        card = make_card()

        listing = mode == "list"
        layout = QHBoxLayout(card) if listing else QVBoxLayout(card)
        layout.setContentsMargins(9, 8, 9, 8)
        layout.setSpacing(9 if listing else 6)
        thumb = _ClickableThumb()
        width, height = {"list": (56, 36), "grid": (240, 96), "large": (340, 140)}[mode]
        if listing:
            thumb.setFixedWidth(width + 8)
        thumb.setFixedHeight(height + 8)
        thumb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setCursor(Qt.CursorShape.PointingHandCursor)
        thumb.setToolTip("Нажмите, чтобы открыть в редакторе")
        thumb.setStyleSheet(
            f"QLabel {{ background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 7px; }}"
            f"QLabel:hover {{ border-color: {t['accent']}; }}")
        thumb.setPixmap(thumb_pm.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation))
        thumb.clicked.connect(on_open_editor)
        layout.addWidget(thumb)
        info = QVBoxLayout()
        info.setSpacing(3)
        heading = QHBoxLayout()
        filename = FileLabel(Path(title).stem if title.lower().endswith("." + badge_text.lower()) else title)
        filename.setToolTip(title)
        heading.addWidget(filename, 1)
        badge = QLabel(badge_text)
        badge.setObjectName("QuickHint")
        heading.addWidget(badge)
        info.addLayout(heading)
        details = QLabel(subtitle)
        details.setObjectName("MutedLabel")
        details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        info.addWidget(details)
        layout.addLayout(info, 1)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        open_btn = QPushButton("Открыть")
        open_btn.setObjectName("SoftSmallButton")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(on_open_editor)
        actions.addWidget(open_btn, 1)
        actions.addWidget(remove_action(remove_tooltip, on_remove))
        layout.addLayout(actions)

        card.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
        card.addAction(tr("Копия"), on_copy)
        card.addAction(tr(save_label), on_save_or_reveal)
        return card

    def _build_session_card(self, rec: ScreenshotRecord, mode: str = "grid") -> QFrame:
        # QPushButton.clicked supplies a bool. Keep card callbacks strictly zero-argument.
        is_saved = bool(rec.saved_path and safe_is_file(rec.saved_path))
        title = Path(rec.saved_path).name if is_saved else f"Снимок {rec.created_at}"
        sub = f"{rec.created_at} · {rec.pixmap.width()}×{rec.pixmap.height()}"
        return self._build_card_shell(
            thumb_pm=rec.pixmap,
            title=title,
            subtitle=sub,
            badge_text=Path(rec.saved_path).suffix[1:].upper() if is_saved else "Буфер",
            on_open_editor=lambda: self.open_editor_for_record(rec),
            on_copy=lambda: self._copy_record_now(rec),
            save_label="В папке" if is_saved else "Сохранить",
            on_save_or_reveal=(
                (lambda: self._reveal_disk_file(Path(rec.saved_path))) if is_saved
                else (lambda: self._save_record_now(rec))
            ),
            on_remove=lambda: self._remove_record(rec),
            remove_tooltip="Убрать из ленты сессии",
            mode=mode,
        )

    def _build_disk_card(self, item: _DiskShotItem, mode: str = "grid") -> QFrame:
        path = item.path
        name = path.name
        dt_str = datetime.fromtimestamp(item.mtime).strftime("%d.%m %H:%M")
        sub = f"{dt_str} · {item.width}×{item.height}"
        return self._build_card_shell(
            thumb_pm=item.thumb,
            title=name,
            subtitle=sub,
            badge_text=item.path.suffix.lstrip(".").upper(),
            on_open_editor=lambda: self.open_editor_for_disk_file(path),
            on_copy=lambda: self._copy_disk_file(path),
            save_label="В папке",
            on_save_or_reveal=lambda: self._reveal_disk_file(path),
            on_remove=lambda: self._delete_disk_file(path),
            remove_tooltip="Удалить файл с диска",
            mode=mode,
        )

    def apply_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        if self._library_loaded:
            self._render_library()
        for editor in list(self._open_editors):
            try:
                editor.apply_theme(theme_name, accent_name)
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
