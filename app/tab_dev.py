"""Dev Pocket ('Dev-карман'): 100% offline developer utilities (Diff, JSON, Base64/URL/JWT, Passwords/Hashes, Timestamp, Color Picker)."""

from __future__ import annotations

import base64
import difflib
import hashlib
import html
import json
import secrets
import string
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .color_picker import format_color_formats
from .config import AppSettings, save_settings
from .hotkeys import get_hotkey_label
from .i18n import tr
from .icons import SkeuoIconLabel, bind_icon, get_icon
from .styles import FlowLayout, SegmentedControl, get_theme, make_card, make_divider
from .toast import show_toast


def _decode_jwt_part(part: str) -> dict:
    padded = part + "=" * ((4 - len(part) % 4) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def _format_relative_delta(delta_sec: float) -> str:
    future = delta_sec >= 0
    sec = abs(int(round(delta_sec)))
    if sec < 60:
        span = f"{sec} с"
    elif sec < 3600:
        span = f"{sec // 60} мин {sec % 60} с"
    elif sec < 86400:
        span = f"{sec // 3600} ч {(sec % 3600) // 60} мин"
    else:
        span = f"{sec // 86400} дн {(sec % 86400) // 3600} ч"
    return f"через {span}" if future else f"{span} назад"


class _FileHashWorker(QThread):
    """Non-blocking streaming file hash calculator (MD5, SHA-1, SHA-256, SHA-512) with cooperative cancel."""

    progress = Signal(int)  # 0..100
    finished_hash = Signal(bool, dict, str, str)  # ok, hashes, filename, error_msg

    def __init__(self, file_path: Path, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._path = file_path
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            total = self._path.stat().st_size
            done = 0
            last_pct = -1
            h_md5 = hashlib.md5()
            h_sha1 = hashlib.sha1()
            h_sha256 = hashlib.sha256()
            h_sha512 = hashlib.sha512()
            with self._path.open("rb") as fh:
                while True:
                    if self._cancelled:
                        self.finished_hash.emit(False, {}, self._path.name, "cancelled")
                        return
                    chunk = fh.read(1024 * 1024)
                    if not chunk:
                        break
                    h_md5.update(chunk)
                    h_sha1.update(chunk)
                    h_sha256.update(chunk)
                    h_sha512.update(chunk)
                    done += len(chunk)
                    if total > 0:
                        pct = min(100, int(done * 100 / total))
                        if pct != last_pct:
                            last_pct = pct
                            self.progress.emit(pct)
            self.finished_hash.emit(
                True,
                {
                    "md5": h_md5.hexdigest(),
                    "sha1": h_sha1.hexdigest(),
                    "sha256": h_sha256.hexdigest(),
                    "sha512": h_sha512.hexdigest(),
                },
                self._path.name,
                "",
            )
        except OSError as exc:
            self.finished_hash.emit(False, {}, self._path.name, str(exc))


class DevPocketTab(QWidget):
    """Offline developer utility suite with 6 focused sub-tools and zero idle CPU overhead."""

    result_copied = Signal(str, str)
    pick_color_requested = Signal()
    open_settings_requested = Signal(str)

    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self._last_unified_diff: str = ""
        self._hash_worker: Optional[_FileHashWorker] = None
        self._selected_color = QColor(
            settings.recent_colors[0] if settings.recent_colors else "#38bdf8"
        )

        # Single-shot debounce timer for live diff (0% CPU when idle!)
        self._diff_timer = QTimer(self)
        self._diff_timer.setSingleShot(True)
        self._diff_timer.setInterval(260)
        self._diff_timer.timeout.connect(self._run_diff)

        self._build_ui()
        self.sync_from_settings()
        self._refresh_now_timestamp()
        self._generate_password()
        self._generate_uuid()
        self._display_selected_color(self._selected_color, copy=False)
        self._render_color_history()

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
        root.setContentsMargins(18, 14, 18, 18)
        root.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # Top sub-tool switcher bar (wraps smoothly on narrow windows)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._tool_names = {
            "diff": "Diff",
            "json": "JSON",
            "codecs": "Base64 / JWT",
            "gen": "Пароли и Хеши",
            "time": "Время",
            "colors": "Пипетка",
        }
        self.sub_nav = SegmentedControl(list(self._tool_names.items()), wrap=True)
        for key, icon in (("diff", "diff"), ("json", "json"), ("codecs", "base64"),
                          ("gen", "password"), ("time", "time"), ("colors", "pipette")):
            self.sub_nav.set_button_icon(key, icon)
        self.sub_nav.changed.connect(self._on_sub_changed)
        bar.addWidget(self.sub_nav, stretch=1)

        offline_badge = QLabel("100% локально")
        offline_badge.setObjectName("TagOk")
        offline_badge.setToolTip("Все данные обрабатываются только на вашем ПК, ничего не отправляется в интернет")
        bar.addWidget(offline_badge, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        root.addLayout(bar)

        # Stacked sub-tools
        self.sub_stack = QStackedWidget()
        self._sub_pages: dict[str, QWidget] = {
            "diff": self._build_diff_panel(),
            "json": self._build_json_panel(),
            "codecs": self._build_codecs_panel(),
            "gen": self._build_gen_hash_panel(),
            "time": self._build_time_panel(),
            "colors": self._build_color_panel(),
        }
        for page in self._sub_pages.values():
            self.sub_stack.addWidget(page)
        root.addWidget(self.sub_stack, stretch=1)

    def _copy_result(self, text: str) -> None:
        if not text:
            return
        QApplication.clipboard().setText(text)
        # Never forward clipboard contents, tokens or credentials to the activity feed.
        key = self.sub_nav.value()
        if key in self._tool_names:
            self.result_copied.emit(key, self._tool_names[key])

    def _on_sub_changed(self, key: str) -> None:
        if key in self._sub_pages:
            self.sub_stack.setCurrentWidget(self._sub_pages[key])

    def open_subtool(self, key: str) -> None:
        if key in self._sub_pages:
            self.sub_nav.set_value(key, emit=False)
            self.sub_stack.setCurrentWidget(self._sub_pages[key])

    # ======================================================================
    # 1. Text / Config Diff
    # ======================================================================
    def _build_diff_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        editors_row = QHBoxLayout()
        editors_row.setSpacing(10)

        # Left (A)
        card_a = make_card()
        la = QVBoxLayout(card_a)
        la.setContentsMargins(12, 10, 12, 10)
        la.setSpacing(6)
        ha = QHBoxLayout()
        lbl_a = QLabel("Было (A)")
        lbl_a.setObjectName("SectionTitle")
        ha.addWidget(lbl_a)
        ha.addStretch()
        file_a = QPushButton("Файл…")
        file_a.setObjectName("SmallButton")
        file_a.setCursor(Qt.CursorShape.PointingHandCursor)
        file_a.clicked.connect(lambda: self._load_text_file(self.diff_left))
        ha.addWidget(file_a)
        paste_a = QPushButton("Вставить")
        paste_a.setObjectName("SmallButton")
        paste_a.setCursor(Qt.CursorShape.PointingHandCursor)
        paste_a.clicked.connect(lambda: self._paste_into(self.diff_left))
        ha.addWidget(paste_a)
        la.addLayout(ha)

        self.diff_left = QPlainTextEdit()
        self.diff_left.setObjectName("CodeEdit")
        self.diff_left.setPlaceholderText("Вставьте исходный текст, код или конфиг…")
        self.diff_left.setMinimumWidth(0)
        self.diff_left.setMinimumHeight(175)
        self.diff_left.textChanged.connect(self._schedule_diff)
        la.addWidget(self.diff_left)
        editors_row.addWidget(card_a, stretch=1)

        # Right (B)
        card_b = make_card()
        lb = QVBoxLayout(card_b)
        lb.setContentsMargins(12, 10, 12, 10)
        lb.setSpacing(6)
        hb = QHBoxLayout()
        lbl_b = QLabel("Стало (B)")
        lbl_b.setObjectName("SectionTitle")
        hb.addWidget(lbl_b)
        hb.addStretch()
        file_b = QPushButton("Файл…")
        file_b.setObjectName("SmallButton")
        file_b.setCursor(Qt.CursorShape.PointingHandCursor)
        file_b.clicked.connect(lambda: self._load_text_file(self.diff_right))
        hb.addWidget(file_b)
        paste_b = QPushButton("Вставить")
        paste_b.setObjectName("SmallButton")
        paste_b.setCursor(Qt.CursorShape.PointingHandCursor)
        paste_b.clicked.connect(lambda: self._paste_into(self.diff_right))
        hb.addWidget(paste_b)
        lb.addLayout(hb)

        self.diff_right = QPlainTextEdit()
        self.diff_right.setObjectName("CodeEdit")
        self.diff_right.setPlaceholderText("Вставьте изменённый текст для сравнения…")
        self.diff_right.setMinimumWidth(0)
        self.diff_right.setMinimumHeight(175)
        self.diff_right.textChanged.connect(self._schedule_diff)
        lb.addWidget(self.diff_right)
        editors_row.addWidget(card_b, stretch=1)

        lay.addLayout(editors_row)

        # Controls bar (wraps smoothly on narrow windows)
        ctrl = FlowLayout(h_spacing=8, v_spacing=8)
        cmp_btn = QPushButton("Сравнить")
        bind_icon(cmp_btn, "compare", 17, variant="on_accent")
        cmp_btn.setObjectName("PrimaryButton")
        cmp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cmp_btn.clicked.connect(self._run_diff)
        ctrl.addWidget(cmp_btn)

        swap_btn = QPushButton("Поменять")
        bind_icon(swap_btn, "swap", 17, variant="action")
        swap_btn.setObjectName("SmallButton")
        swap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        swap_btn.clicked.connect(self._swap_diff_inputs)
        ctrl.addWidget(swap_btn)

        clr_btn = QPushButton("Очистить")
        clr_btn.setObjectName("SmallButton")
        clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clr_btn.clicked.connect(self._clear_diff)
        ctrl.addWidget(clr_btn)

        self.diff_ignore_ws = QCheckBox("Игнорировать пробелы")
        self.diff_ignore_ws.stateChanged.connect(self._run_diff)
        ctrl.addWidget(self.diff_ignore_ws)

        self.diff_stats_lbl = QLabel("Ожидание текста")
        self.diff_stats_lbl.setObjectName("TagNeutral")
        ctrl.addWidget(self.diff_stats_lbl)

        self.copy_diff_btn = QPushButton("Копировать Diff")
        self.copy_diff_btn.setObjectName("SoftSmallButton")
        self.copy_diff_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_diff_btn.clicked.connect(self._copy_diff)
        ctrl.addWidget(self.copy_diff_btn)
        lay.addLayout(ctrl)

        # Result view
        res_card = make_card()
        rc = QVBoxLayout(res_card)
        rc.setContentsMargins(12, 10, 12, 10)
        rc.setSpacing(6)
        rt = QLabel("Результат сравнения (Unified Diff)")
        rt.setObjectName("SectionTitle")
        rc.addWidget(rt)

        self.diff_view = QTextEdit()
        self.diff_view.setObjectName("DiffView")
        self.diff_view.setReadOnly(True)
        self.diff_view.setMinimumHeight(210)
        self.diff_view.setPlaceholderText("Здесь появятся добавленные (+) и удалённые (−) строки…")
        rc.addWidget(self.diff_view)
        lay.addWidget(res_card, stretch=1)

        return w

    def _schedule_diff(self) -> None:
        self._diff_timer.start()

    def _load_text_file(self, target: QPlainTextEdit) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, "Открыть текстовый файл", "", "Все файлы (*.*)")
        if not chosen:
            return
        try:
            text = Path(chosen).read_text(encoding="utf-8", errors="replace")
            target.setPlainText(text)
        except OSError:
            pass

    def _paste_into(self, target: QPlainTextEdit) -> None:
        txt = QApplication.clipboard().text()
        if txt:
            target.setPlainText(txt)

    def _swap_diff_inputs(self) -> None:
        a = self.diff_left.toPlainText()
        b = self.diff_right.toPlainText()
        self.diff_left.setPlainText(b)
        self.diff_right.setPlainText(a)
        self._run_diff()

    def _clear_diff(self) -> None:
        self.diff_left.clear()
        self.diff_right.clear()
        self.diff_view.clear()
        self._last_unified_diff = ""
        self.diff_stats_lbl.setText("Ожидание текста")
        self.diff_stats_lbl.setObjectName("TagNeutral")
        self.diff_stats_lbl.style().unpolish(self.diff_stats_lbl)
        self.diff_stats_lbl.style().polish(self.diff_stats_lbl)

    def _copy_diff(self) -> None:
        if self._last_unified_diff:
            self._copy_result(self._last_unified_diff)
            self.diff_stats_lbl.setText("Diff скопирован ✓")

    def _run_diff(self) -> None:
        raw_a = self.diff_left.toPlainText()
        raw_b = self.diff_right.toPlainText()
        if not raw_a and not raw_b:
            self.diff_view.clear()
            self._last_unified_diff = ""
            self.diff_stats_lbl.setText("Ожидание текста")
            return

        lines_a = raw_a.splitlines()
        lines_b = raw_b.splitlines()
        if self.diff_ignore_ws.isChecked():
            cmp_a = [ln.strip() for ln in lines_a]
            cmp_b = [ln.strip() for ln in lines_b]
        else:
            cmp_a, cmp_b = lines_a, lines_b

        diff_lines = list(
            difflib.unified_diff(cmp_a, cmp_b, fromfile=tr("Было (A)"), tofile=tr("Стало (B)"), lineterm="", n=3)
        )
        self._last_unified_diff = "\n".join(diff_lines)

        t = get_theme(self.settings.ui_theme, self.settings.ui_accent)
        if not diff_lines:
            self.diff_stats_lbl.setText("✓ Тексты идентичны")
            self.diff_stats_lbl.setObjectName("TagOk")
            self.diff_stats_lbl.style().unpolish(self.diff_stats_lbl)
            self.diff_stats_lbl.style().polish(self.diff_stats_lbl)
            same_msg = tr("✓ Различий не найдено — оба блока полностью совпадают.")
            self.diff_view.setHtml(
                f"<div style='color:{t['ok_text']}; font-family:Cascadia Mono,Consolas,monospace;'>"
                f"{same_msg}</div>"
            )
            return

        added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
        self.diff_stats_lbl.setText(f"+{added}  /  −{removed}")
        self.diff_stats_lbl.setObjectName("ThemeBadge")
        self.diff_stats_lbl.style().unpolish(self.diff_stats_lbl)
        self.diff_stats_lbl.style().polish(self.diff_stats_lbl)

        add_bg = "rgba(52, 211, 153, 0.16)" if t["is_dark"] else "#dcfce7"
        add_fg = "#6ee7b7" if t["is_dark"] else "#166534"
        del_bg = "rgba(251, 113, 133, 0.16)" if t["is_dark"] else "#ffe4e6"
        del_fg = "#fda4af" if t["is_dark"] else "#9f1239"
        hdr_bg = t["accent_soft"]
        hdr_fg = t["accent"]

        max_preview_lines = 4000
        preview_lines = diff_lines[:max_preview_lines]
        html_parts = ["<pre style='margin:0; font-family:Cascadia Mono,Consolas,monospace; font-size:12.5px;'>"]
        for ln in preview_lines:
            esc = html.escape(ln) if ln else " "
            if ln.startswith("+++") or ln.startswith("---") or ln.startswith("@@"):
                html_parts.append(f"<div style='background:{hdr_bg}; color:{hdr_fg}; padding:1px 4px;'>{esc}</div>")
            elif ln.startswith("+"):
                html_parts.append(f"<div style='background:{add_bg}; color:{add_fg}; padding:1px 4px;'>{esc}</div>")
            elif ln.startswith("-"):
                html_parts.append(f"<div style='background:{del_bg}; color:{del_fg}; padding:1px 4px;'>{esc}</div>")
            else:
                html_parts.append(f"<div style='color:{t['text_2']}; padding:1px 4px;'>{esc}</div>")
        if len(diff_lines) > max_preview_lines:
            omitted = len(diff_lines) - max_preview_lines
            notice = tr(f"… скрыто ещё {omitted} строк для плавности интерфейса (кнопка «Копировать diff» скопирует всё)")
            html_parts.append(
                f"<div style='background:{hdr_bg}; color:{hdr_fg}; padding:4px 6px; margin-top:4px;'>"
                f"{html.escape(notice)}</div>"
            )
        html_parts.append("</pre>")
        self.diff_view.setHtml("".join(html_parts))

    # ======================================================================
    # 2. JSON Formatter & Validator
    # ======================================================================
    def _build_json_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        card = make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(10)

        top = FlowLayout(h_spacing=6, v_spacing=6)
        fmt_btn = QPushButton("Форматировать")
        bind_icon(fmt_btn, "json", 17, variant="on_accent")
        fmt_btn.setObjectName("PrimaryButton")
        fmt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fmt_btn.clicked.connect(lambda: self._process_json(minify=False))
        top.addWidget(fmt_btn)

        min_btn = QPushButton("Сжать")
        min_btn.setObjectName("SoftButton")
        min_btn.setToolTip("Минифицировать JSON в одну строку")
        min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        min_btn.clicked.connect(lambda: self._process_json(minify=True))
        top.addWidget(min_btn)

        self.json_indent_combo = QComboBox()
        self.json_indent_combo.addItem("2 пр.", 2)
        self.json_indent_combo.addItem("4 пр.", 4)
        self.json_indent_combo.setMinimumWidth(82)
        top.addWidget(self.json_indent_combo)

        self.json_sort_chk = QCheckBox("Сорт. ключи")
        top.addWidget(self.json_sort_chk)

        paste_btn = QPushButton("Вставить")
        paste_btn.setObjectName("SmallButton")
        paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        paste_btn.clicked.connect(self._paste_and_format_json)
        top.addWidget(paste_btn)

        copy_btn = QPushButton("Копия")
        copy_btn.setObjectName("SmallButton")
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.clicked.connect(self._copy_json)
        top.addWidget(copy_btn)

        clr_btn = QPushButton("✕")
        clr_btn.setObjectName("SmallButton")
        clr_btn.setFixedWidth(28)
        clr_btn.setToolTip("Очистить")
        clr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clr_btn.clicked.connect(self._clear_json)
        top.addWidget(clr_btn)
        cl.addLayout(top)

        self.json_banner = QLabel("Вставьте JSON — форматирование и проверка синтаксиса выполняются локально.")
        self.json_banner.setObjectName("BannerNormal")
        self.json_banner.setWordWrap(True)
        cl.addWidget(self.json_banner)

        self.json_edit = QPlainTextEdit()
        self.json_edit.setObjectName("CodeEdit")
        self.json_edit.setPlaceholderText('{\n  "service": "PrismTools",\n  "offline": true\n}')
        self.json_edit.setMinimumHeight(400)
        cl.addWidget(self.json_edit, stretch=1)

        lay.addWidget(card, stretch=1)
        return w

    def _set_json_banner(self, text: str, kind: str = "normal") -> None:
        names = {"normal": "BannerNormal", "success": "BannerSuccess", "error": "BannerError", "warning": "BannerWarning"}
        self.json_banner.setText(text)
        self.json_banner.setObjectName(names.get(kind, "BannerNormal"))
        self.json_banner.style().unpolish(self.json_banner)
        self.json_banner.style().polish(self.json_banner)

    def _paste_and_format_json(self) -> None:
        txt = QApplication.clipboard().text().strip()
        if txt:
            self.json_edit.setPlainText(txt)
            self._process_json(minify=False)

    def _copy_json(self) -> None:
        txt = self.json_edit.toPlainText()
        if txt:
            self._copy_result(txt)
            self._set_json_banner("JSON скопирован в буфер обмена ✓", "success")
            show_toast("JSON скопирован", "Готов ко вставке через Ctrl+V", kind="success", duration_ms=2200)

    def _clear_json(self) -> None:
        self.json_edit.clear()
        self._set_json_banner("Вставьте JSON — форматирование и проверка синтаксиса выполняются локально.", "normal")

    def _process_json(self, minify: bool = False) -> None:
        raw = self.json_edit.toPlainText().strip()
        if not raw:
            self._set_json_banner("Поле пустое — вставьте JSON для проверки.", "warning")
            return
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            err_txt = f"Строка {exc.lineno}, колонка {exc.colno}: {exc.msg}"
            self._set_json_banner(f"Ошибка JSON ({err_txt})", "error")
            show_toast("Ошибка синтаксиса JSON", err_txt, kind="error")
            return

        sort_keys = self.json_sort_chk.isChecked()
        if minify:
            out = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"), sort_keys=sort_keys)
        else:
            indent = int(self.json_indent_combo.currentData() or 2)
            out = json.dumps(parsed, ensure_ascii=False, indent=indent, sort_keys=sort_keys)

        self.json_edit.setPlainText(out)
        size_bytes = len(out.encode("utf-8"))
        kind_info = f"ключей: {len(parsed)}" if isinstance(parsed, dict) else (
            f"элементов: {len(parsed)}" if isinstance(parsed, list) else type(parsed).__name__
        )
        action = "Минифицировано" if minify else "Отформатировано"
        self._set_json_banner(f"✓ Валидный JSON · {action} ({kind_info}, {size_bytes} Б)", "success")

    # ======================================================================
    # 3. Codecs: Base64 / URL / JWT Decoder
    # ======================================================================
    def _build_codecs_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Card 1: Base64 & URL
        c1 = make_card()
        l1 = QVBoxLayout(c1)
        l1.setContentsMargins(14, 12, 14, 12)
        l1.setSpacing(8)

        h1 = QHBoxLayout()
        t1 = QLabel("Base64 и URL-кодирование")
        t1.setObjectName("DropTitle")
        h1.addWidget(t1)
        h1.addStretch()
        self.codec_mode = SegmentedControl([("b64", "Base64"), ("url", "URL-encode")])
        self.codec_mode.set_button_icon("url", "url")
        h1.addWidget(self.codec_mode)
        l1.addLayout(h1)

        io_row = QHBoxLayout()
        io_row.setSpacing(10)

        self.codec_in = QPlainTextEdit()
        self.codec_in.setObjectName("CodeEdit")
        self.codec_in.setPlaceholderText("Исходный текст или закодированная строка…")
        self.codec_in.setMinimumWidth(0)
        self.codec_in.setFixedHeight(106)
        io_row.addWidget(self.codec_in, stretch=1)

        self.codec_out = QPlainTextEdit()
        self.codec_out.setObjectName("CodeEdit")
        self.codec_out.setPlaceholderText("Результат…")
        self.codec_out.setReadOnly(True)
        self.codec_out.setMinimumWidth(0)
        self.codec_out.setFixedHeight(106)
        io_row.addWidget(self.codec_out, stretch=1)
        l1.addLayout(io_row)

        b1 = QHBoxLayout()
        b1.setSpacing(8)
        enc_btn = QPushButton("Кодировать →")
        enc_btn.setObjectName("PrimaryButton")
        enc_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        enc_btn.clicked.connect(lambda: self._run_codec(encode=True))
        b1.addWidget(enc_btn)

        dec_btn = QPushButton("Декодировать →")
        dec_btn.setObjectName("SoftButton")
        dec_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dec_btn.clicked.connect(lambda: self._run_codec(encode=False))
        b1.addWidget(dec_btn)

        b1.addStretch()
        self.codec_status = QLabel("")
        self.codec_status.setObjectName("MutedLabel")
        b1.addWidget(self.codec_status)

        copy_c = QPushButton("Копировать результат")
        copy_c.setObjectName("SmallButton")
        copy_c.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_c.clicked.connect(self._copy_codec_out)
        b1.addWidget(copy_c)
        l1.addLayout(b1)
        lay.addWidget(c1)

        # Card 2: Offline JWT Inspector
        c2 = make_card()
        l2 = QVBoxLayout(c2)
        l2.setContentsMargins(14, 12, 14, 12)
        l2.setSpacing(8)

        h2 = QHBoxLayout()
        t2 = QLabel("Локальный декодер JWT")
        t2.setObjectName("DropTitle")
        h2.addWidget(t2)
        h2.addStretch()

        self.jwt_exp_badge = QLabel("Вставьте JWT-токен")
        self.jwt_exp_badge.setObjectName("TagNeutral")
        h2.addWidget(self.jwt_exp_badge)

        jwt_paste = QPushButton("Вставить токен")
        bind_icon(jwt_paste, "jwt", 17, variant="tile")
        jwt_paste.setObjectName("SmallButton")
        jwt_paste.setCursor(Qt.CursorShape.PointingHandCursor)
        jwt_paste.clicked.connect(self._paste_jwt)
        h2.addWidget(jwt_paste)
        l2.addLayout(h2)

        self.jwt_input = QLineEdit()
        self.jwt_input.setMinimumWidth(0)
        self.jwt_input.setPlaceholderText("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOi...")
        self.jwt_input.setClearButtonEnabled(True)
        self.jwt_input.textChanged.connect(self._decode_jwt)
        l2.addWidget(self.jwt_input)

        jwt_cols = QHBoxLayout()
        jwt_cols.setSpacing(10)

        v_hdr = QVBoxLayout()
        v_hdr.setSpacing(4)
        v_hdr.addWidget(QLabel("Header"))
        self.jwt_header_view = QPlainTextEdit()
        self.jwt_header_view.setObjectName("CodeEdit")
        self.jwt_header_view.setReadOnly(True)
        self.jwt_header_view.setMinimumWidth(0)
        self.jwt_header_view.setMinimumHeight(150)
        v_hdr.addWidget(self.jwt_header_view)
        jwt_cols.addLayout(v_hdr, stretch=2)

        v_pay = QVBoxLayout()
        v_pay.setSpacing(4)
        ph = QHBoxLayout()
        ph.addWidget(QLabel("Payload"))
        ph.addStretch()
        copy_pay = QPushButton("Копировать Payload")
        copy_pay.setObjectName("SmallButton")
        copy_pay.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_pay.clicked.connect(
            lambda: self._copy_result(self.jwt_payload_view.toPlainText())
        )
        ph.addWidget(copy_pay)
        v_pay.addLayout(ph)

        self.jwt_payload_view = QPlainTextEdit()
        self.jwt_payload_view.setObjectName("CodeEdit")
        self.jwt_payload_view.setReadOnly(True)
        self.jwt_payload_view.setMinimumWidth(0)
        self.jwt_payload_view.setMinimumHeight(150)
        v_pay.addWidget(self.jwt_payload_view)
        jwt_cols.addLayout(v_pay, stretch=3)

        l2.addLayout(jwt_cols)
        lay.addWidget(c2, stretch=1)
        return w

    def _run_codec(self, encode: bool) -> None:
        raw = self.codec_in.toPlainText()
        mode = self.codec_mode.value()
        try:
            if mode == "b64":
                if encode:
                    res = base64.b64encode(raw.encode("utf-8")).decode("ascii")
                else:
                    cleaned = raw.strip()
                    padded = cleaned + "=" * ((4 - len(cleaned) % 4) % 4)
                    res = base64.b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")
            else:
                res = urllib.parse.quote(raw, safe="") if encode else urllib.parse.unquote(raw)
            self.codec_out.setPlainText(res)
            self.codec_status.setText("Готово ✓")
        except Exception as exc:
            self.codec_status.setText(f"Ошибка: {exc}")

    def _copy_codec_out(self) -> None:
        txt = self.codec_out.toPlainText()
        if txt:
            self._copy_result(txt)
            self.codec_status.setText("Скопировано ✓")

    def _paste_jwt(self) -> None:
        txt = QApplication.clipboard().text().strip()
        if txt:
            self.jwt_input.setText(txt)

    def _decode_jwt(self) -> None:
        token = self.jwt_input.text().strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        if not token:
            self.jwt_header_view.clear()
            self.jwt_payload_view.clear()
            self.jwt_exp_badge.setText("Вставьте JWT-токен")
            self.jwt_exp_badge.setObjectName("TagNeutral")
            self.jwt_exp_badge.style().unpolish(self.jwt_exp_badge)
            self.jwt_exp_badge.style().polish(self.jwt_exp_badge)
            return

        parts = token.split(".")
        if len(parts) < 2:
            self.jwt_exp_badge.setText("Некорректный формат JWT")
            self.jwt_exp_badge.setObjectName("TagNeutral")
            self.jwt_exp_badge.style().unpolish(self.jwt_exp_badge)
            self.jwt_exp_badge.style().polish(self.jwt_exp_badge)
            return

        try:
            hdr = _decode_jwt_part(parts[0])
            pay = _decode_jwt_part(parts[1])
            self.jwt_header_view.setPlainText(json.dumps(hdr, ensure_ascii=False, indent=2))
            self.jwt_payload_view.setPlainText(json.dumps(pay, ensure_ascii=False, indent=2))

            exp = pay.get("exp")
            if isinstance(exp, (int, float)):
                now_ts = datetime.now(timezone.utc).timestamp()
                exp_dt = datetime.fromtimestamp(exp).strftime("%d.%m.%Y %H:%M")
                delta = exp - now_ts
                if delta > 0:
                    self.jwt_exp_badge.setText(f"✓ Активен до {exp_dt}")
                    self.jwt_exp_badge.setToolTip(f"Истекает {_format_relative_delta(delta)}")
                    self.jwt_exp_badge.setObjectName("TagOk")
                else:
                    self.jwt_exp_badge.setText(f"⚠ Истёк {exp_dt}")
                    self.jwt_exp_badge.setToolTip(f"Истёк {_format_relative_delta(delta)}")
                    self.jwt_exp_badge.setObjectName("ThemeBadge")
            else:
                self.jwt_exp_badge.setText("✓ Разобрано (без поля exp)")
                self.jwt_exp_badge.setObjectName("TagOk")
        except Exception as exc:
            self.jwt_header_view.clear()
            self.jwt_payload_view.setPlainText(f"Ошибка разбора JWT: {exc}")
            self.jwt_exp_badge.setText("Ошибка декодирования")
            self.jwt_exp_badge.setObjectName("TagNeutral")

        self.jwt_exp_badge.style().unpolish(self.jwt_exp_badge)
        self.jwt_exp_badge.style().polish(self.jwt_exp_badge)

    # ======================================================================
    # 4. Passwords, UUID & File/Text Hashes
    # ======================================================================
    def _build_gen_hash_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Card 1: Password + UUID Generator
        c1 = make_card()
        l1 = QVBoxLayout(c1)
        l1.setContentsMargins(14, 12, 14, 12)
        l1.setSpacing(10)

        t1 = QLabel("Генератор криптостойких паролей и UUID")
        t1.setObjectName("DropTitle")
        l1.addWidget(t1)

        pw_row = QHBoxLayout()
        pw_row.setSpacing(8)
        self.pw_output = QLineEdit()
        self.pw_output.setMinimumWidth(0)
        self.pw_output.setReadOnly(True)
        self.pw_output.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace; font-size: 14px; font-weight: 600;")
        pw_row.addWidget(self.pw_output, stretch=1)

        pw_gen = QPushButton("Сгенерировать")
        bind_icon(pw_gen, "key", 17, variant="on_accent")
        pw_gen.setObjectName("PrimaryButton")
        pw_gen.setCursor(Qt.CursorShape.PointingHandCursor)
        pw_gen.clicked.connect(self._generate_password)
        pw_row.addWidget(pw_gen)

        pw_copy = QPushButton("Копировать")
        pw_copy.setObjectName("SoftButton")
        pw_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        pw_copy.clicked.connect(lambda: self._copy_result(self.pw_output.text()))
        pw_row.addWidget(pw_copy)
        l1.addLayout(pw_row)

        opts = FlowLayout(h_spacing=10, v_spacing=6)
        self.pw_len_lbl = QLabel("Длина: 20")
        self.pw_len_lbl.setObjectName("SectionTitle")
        self.pw_len_lbl.setFixedWidth(78)
        opts.addWidget(self.pw_len_lbl)

        self.pw_len_slider = QSlider(Qt.Orientation.Horizontal)
        self.pw_len_slider.setRange(8, 64)
        self.pw_len_slider.setValue(20)
        self.pw_len_slider.setFixedWidth(130)
        self.pw_len_slider.valueChanged.connect(self._on_pw_len_changed)
        opts.addWidget(self.pw_len_slider)

        self.pw_upper = QCheckBox("A–Z")
        self.pw_upper.setChecked(True)
        self.pw_upper.stateChanged.connect(self._generate_password)
        opts.addWidget(self.pw_upper)

        self.pw_lower = QCheckBox("a–z")
        self.pw_lower.setChecked(True)
        self.pw_lower.stateChanged.connect(self._generate_password)
        opts.addWidget(self.pw_lower)

        self.pw_digits = QCheckBox("0–9")
        self.pw_digits.setChecked(True)
        self.pw_digits.stateChanged.connect(self._generate_password)
        opts.addWidget(self.pw_digits)

        self.pw_symbols = QCheckBox("!@#$%")
        self.pw_symbols.setChecked(True)
        self.pw_symbols.stateChanged.connect(self._generate_password)
        opts.addWidget(self.pw_symbols)
        l1.addLayout(opts)

        l1.addWidget(make_divider())

        uuid_row = QHBoxLayout()
        uuid_row.setSpacing(8)
        u_lbl = QLabel("UUID v4:")
        u_lbl.setObjectName("SectionTitle")
        uuid_row.addWidget(u_lbl)

        self.uuid_output = QLineEdit()
        self.uuid_output.setMinimumWidth(0)
        self.uuid_output.setReadOnly(True)
        self.uuid_output.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace;")
        uuid_row.addWidget(self.uuid_output, stretch=1)

        u_new = QPushButton("Новый")
        bind_icon(u_new, "uuid", 17, variant="tile")
        u_new.setObjectName("SmallButton")
        u_new.setCursor(Qt.CursorShape.PointingHandCursor)
        u_new.clicked.connect(self._generate_uuid)
        uuid_row.addWidget(u_new)

        u_copy = QPushButton("Копировать")
        u_copy.setObjectName("SoftSmallButton")
        u_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        u_copy.clicked.connect(lambda: self._copy_result(self.uuid_output.text()))
        uuid_row.addWidget(u_copy)

        u_5 = QPushButton("5 шт. в буфер")
        u_5.setObjectName("SmallButton")
        u_5.setCursor(Qt.CursorShape.PointingHandCursor)
        u_5.clicked.connect(self._copy_five_uuids)
        uuid_row.addWidget(u_5)
        l1.addLayout(uuid_row)

        lay.addWidget(c1)

        # Card 2: Text & File Hashes
        c2 = make_card()
        l2 = QVBoxLayout(c2)
        l2.setContentsMargins(14, 12, 14, 12)
        l2.setSpacing(9)

        h2 = QHBoxLayout()
        t2 = QLabel("Хеш-суммы текста и файлов (MD5 / SHA-1 / SHA-256 / SHA-512)")
        t2.setObjectName("DropTitle")
        t2.setWordWrap(True)
        h2.addWidget(t2, stretch=1)

        self.file_hash_btn = QPushButton(" Выбрать файл…")
        bind_icon(self.file_hash_btn, "hash", 17, variant="tile")
        self.file_hash_btn.setObjectName("SoftSmallButton")
        self.file_hash_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.file_hash_btn.clicked.connect(self._hash_file)
        h2.addWidget(self.file_hash_btn)
        l2.addLayout(h2)

        self.hash_input = QLineEdit()
        self.hash_input.setMinimumWidth(0)
        self.hash_input.setPlaceholderText("Введите строку для мгновенного вычисления хешей (или выберите файл справа)…")
        self.hash_input.setClearButtonEnabled(True)
        self.hash_input.textChanged.connect(self._hash_text)
        l2.addWidget(self.hash_input)

        self.hash_source_lbl = QLabel("Источник: текст")
        self.hash_source_lbl.setObjectName("MutedLabel")
        l2.addWidget(self.hash_source_lbl)

        self._hash_fields: dict[str, QLineEdit] = {}
        for algo in ("md5", "sha1", "sha256", "sha512"):
            r = QHBoxLayout()
            r.setSpacing(8)
            al = QLabel(algo.upper())
            al.setObjectName("TagNeutral")
            al.setFixedWidth(74)
            al.setAlignment(Qt.AlignmentFlag.AlignCenter)
            r.addWidget(al)

            ed = QLineEdit()
            ed.setMinimumWidth(0)
            ed.setReadOnly(True)
            ed.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12px;")
            r.addWidget(ed, stretch=1)
            self._hash_fields[algo] = ed

            cp = QPushButton("Копия")
            cp.setObjectName("SmallButton")
            cp.setCursor(Qt.CursorShape.PointingHandCursor)
            cp.clicked.connect(lambda _c=False, a=algo: self._copy_result(self._hash_fields[a].text()))
            r.addWidget(cp)
            l2.addLayout(r)

        lay.addWidget(c2)
        lay.addStretch(1)
        return w

    def _on_pw_len_changed(self, val: int) -> None:
        self.pw_len_lbl.setText(f"Длина: {val}")
        self._generate_password()

    def _generate_password(self) -> None:
        alphabet = ""
        if self.pw_upper.isChecked():
            alphabet += string.ascii_uppercase
        if self.pw_lower.isChecked():
            alphabet += string.ascii_lowercase
        if self.pw_digits.isChecked():
            alphabet += string.digits
        if self.pw_symbols.isChecked():
            alphabet += "!@#$%^&*()-_=+[]{}?"
        if not alphabet:
            alphabet = string.ascii_letters + string.digits
        length = self.pw_len_slider.value()
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        self.pw_output.setText(pw)

    def _generate_uuid(self) -> None:
        self.uuid_output.setText(str(uuid.uuid4()))

    def _copy_five_uuids(self) -> None:
        batch = "\n".join(str(uuid.uuid4()) for _ in range(5))
        self._copy_result(batch)
        self.uuid_output.setText(batch.splitlines()[0])

    def _hash_text(self, text: str) -> None:
        self.hash_source_lbl.setText("Источник: текст (UTF-8)")
        if not text:
            for ed in self._hash_fields.values():
                ed.clear()
            return
        data = text.encode("utf-8")
        self._hash_fields["md5"].setText(hashlib.md5(data).hexdigest())
        self._hash_fields["sha1"].setText(hashlib.sha1(data).hexdigest())
        self._hash_fields["sha256"].setText(hashlib.sha256(data).hexdigest())
        self._hash_fields["sha512"].setText(hashlib.sha512(data).hexdigest())

    def _hash_file(self) -> None:
        if self._hash_worker is not None and self._hash_worker.isRunning():
            self._hash_worker.cancel()
            self.hash_source_lbl.setText("Отмена расчёта хешей…")
            return

        chosen, _ = QFileDialog.getOpenFileName(self, "Выберите файл для расчёта хеш-сумм", "", "Все файлы (*.*)")
        if not chosen:
            return
        p = Path(chosen)
        self._hash_filename = p.name
        self.hash_source_lbl.setText(f"Вычисление хешей: {p.name} (0%)…")
        self.file_hash_btn.setText(" Отменить")
        for ed in self._hash_fields.values():
            ed.setText("…")

        worker = _FileHashWorker(p, self)
        worker.progress.connect(self._on_hash_progress)
        worker.finished_hash.connect(self._on_hash_finished)
        worker.finished.connect(self._on_hash_thread_done)
        self._hash_worker = worker
        worker.start()

    def _on_hash_progress(self, pct: int) -> None:
        name = getattr(self, "_hash_filename", "")
        self.hash_source_lbl.setText(f"Вычисление хешей: {name} ({pct}%)…")

    def _on_hash_finished(self, ok: bool, hashes: dict, filename: str, error_msg: str) -> None:
        self.file_hash_btn.setText(" Выбрать файл…")
        if ok:
            for algo, val in hashes.items():
                if algo in self._hash_fields:
                    self._hash_fields[algo].setText(val)
            self.hash_source_lbl.setText(f"Источник: файл {filename}")
        elif error_msg == "cancelled":
            for ed in self._hash_fields.values():
                ed.clear()
            self.hash_source_lbl.setText("Расчёт хеш-сумм отменён")
        else:
            for ed in self._hash_fields.values():
                ed.clear()
            self.hash_source_lbl.setText(f"Ошибка чтения файла: {error_msg}")

    def _on_hash_thread_done(self) -> None:
        self._hash_worker = None

    def is_busy(self) -> bool:
        return self._hash_worker is not None and self._hash_worker.isRunning()

    def wait_for_stop(self) -> None:
        if self._hash_worker is not None and self._hash_worker.isRunning():
            self._hash_worker.cancel()
            self._hash_worker.wait(3000)

    # ======================================================================
    # 5. Unix Timestamp Converter
    # ======================================================================
    def _build_time_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Current time card (on-demand refresh, 0% idle CPU)
        c1 = make_card()
        l1 = QVBoxLayout(c1)
        l1.setContentsMargins(14, 12, 14, 12)
        l1.setSpacing(10)

        h1 = QHBoxLayout()
        t1 = QLabel("Текущее время")
        t1.setObjectName("DropTitle")
        h1.addWidget(t1)
        h1.addStretch()

        self.ts_refresh_btn = QPushButton(" Обновить сейчас")
        self.ts_refresh_btn.setObjectName("SoftSmallButton")
        self.ts_refresh_btn.setIcon(get_icon("refresh", 20, self.settings.ui_theme, self.settings.ui_accent))
        self.ts_refresh_btn.setIconSize(QSize(20, 20))
        self.ts_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ts_refresh_btn.clicked.connect(self._refresh_now_timestamp)
        h1.addWidget(self.ts_refresh_btn)
        l1.addLayout(h1)

        now_row = QHBoxLayout()
        now_row.setSpacing(10)
        self.now_sec_edit = QLineEdit()
        self.now_sec_edit.setMinimumWidth(0)
        self.now_sec_edit.setReadOnly(True)
        self.now_sec_edit.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace; font-weight: 600;")
        now_row.addWidget(QLabel("Unix (сек):"))
        now_row.addWidget(self.now_sec_edit, stretch=1)
        cp_sec = QPushButton("Копия")
        cp_sec.setObjectName("SmallButton")
        cp_sec.clicked.connect(lambda: self._copy_result(self.now_sec_edit.text()))
        now_row.addWidget(cp_sec)

        self.now_ms_edit = QLineEdit()
        self.now_ms_edit.setMinimumWidth(0)
        self.now_ms_edit.setReadOnly(True)
        self.now_ms_edit.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace; font-weight: 600;")
        now_row.addWidget(QLabel("Unix (мс):"))
        now_row.addWidget(self.now_ms_edit, stretch=1)
        cp_ms = QPushButton("Копия")
        cp_ms.setObjectName("SmallButton")
        cp_ms.clicked.connect(lambda: self._copy_result(self.now_ms_edit.text()))
        now_row.addWidget(cp_ms)
        l1.addLayout(now_row)

        self.now_human_lbl = QLabel("")
        self.now_human_lbl.setObjectName("MutedLabel")
        l1.addWidget(self.now_human_lbl)
        lay.addWidget(c1)

        # Converter card
        c2 = make_card()
        l2 = QVBoxLayout(c2)
        l2.setContentsMargins(14, 12, 14, 12)
        l2.setSpacing(10)

        t2 = QLabel("Конвертер Timestamp ↔ Дата")
        t2.setObjectName("DropTitle")
        l2.addWidget(t2)

        r_ts = QHBoxLayout()
        r_ts.setSpacing(8)
        r_ts.addWidget(QLabel("Timestamp (сек или мс):"))
        self.ts_input = QLineEdit()
        self.ts_input.setPlaceholderText("Например: 1797693000 или 1797693000000")
        self.ts_input.setClearButtonEnabled(True)
        self.ts_input.textChanged.connect(self._convert_from_ts)
        r_ts.addWidget(self.ts_input, stretch=1)
        l2.addLayout(r_ts)

        self.ts_local_out = QLabel("Локальное: —")
        self.ts_local_out.setObjectName("SectionTitle")
        l2.addWidget(self.ts_local_out)

        self.ts_utc_out = QLabel("UTC (ISO): —")
        self.ts_utc_out.setObjectName("MutedLabel")
        l2.addWidget(self.ts_utc_out)

        l2.addWidget(make_divider())

        r_dt = QHBoxLayout()
        r_dt.setSpacing(8)
        r_dt.addWidget(QLabel("Дата (ГГГГ-ММ-ДД ЧЧ:ММ:СС):"))
        self.dt_input = QLineEdit()
        self.dt_input.setPlaceholderText("2026-12-19 18:30:00")
        self.dt_input.setClearButtonEnabled(True)
        self.dt_input.textChanged.connect(self._convert_from_date)
        r_dt.addWidget(self.dt_input, stretch=1)
        l2.addLayout(r_dt)

        r_dt_out = QHBoxLayout()
        r_dt_out.setSpacing(8)
        self.dt_ts_out = QLineEdit()
        self.dt_ts_out.setReadOnly(True)
        self.dt_ts_out.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace;")
        r_dt_out.addWidget(self.dt_ts_out, stretch=1)

        cp_dt = QPushButton("Копировать Timestamp")
        cp_dt.setObjectName("SoftSmallButton")
        cp_dt.clicked.connect(lambda: self._copy_result(self.dt_ts_out.text()))
        r_dt_out.addWidget(cp_dt)
        l2.addLayout(r_dt_out)

        lay.addWidget(c2)
        lay.addStretch(1)
        return w

    def _refresh_now_timestamp(self) -> None:
        now = datetime.now().astimezone()
        ts = now.timestamp()
        self.now_sec_edit.setText(str(int(ts)))
        self.now_ms_edit.setText(str(int(ts * 1000)))
        utc_str = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.now_human_lbl.setText(f"Локально: {now.strftime('%d.%m.%Y %H:%M:%S')}  ·  UTC: {utc_str}")
        if not self.ts_input.text().strip():
            self.ts_input.setText(str(int(ts)))
        if not self.dt_input.text().strip():
            self.dt_input.setText(now.strftime("%Y-%m-%d %H:%M:%S"))

    def _convert_from_ts(self, text: str) -> None:
        raw = text.strip()
        if not raw:
            self.ts_local_out.setText("Локальное: —")
            self.ts_utc_out.setText("UTC (ISO): —")
            return
        try:
            val = float(raw)
            if abs(val) > 1e11:
                val /= 1000.0
            dt_loc = datetime.fromtimestamp(val).astimezone()
            dt_utc = datetime.fromtimestamp(val, tz=timezone.utc)
            rel = _format_relative_delta(val - datetime.now(timezone.utc).timestamp())
            self.ts_local_out.setText(f"Локальное:  {dt_loc.strftime('%d.%m.%Y %H:%M:%S')}  ({rel})")
            self.ts_utc_out.setText(f"UTC (ISO 8601):  {dt_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}")
        except Exception:
            self.ts_local_out.setText("Локальное: некорректный timestamp")
            self.ts_utc_out.setText("UTC (ISO): —")

    def _convert_from_date(self, text: str) -> None:
        raw = text.strip()
        if not raw:
            self.dt_ts_out.clear()
            return
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(raw, fmt)
                self.dt_ts_out.setText(str(int(dt.timestamp())))
                return
            except ValueError:
                continue
        self.dt_ts_out.setText("Формат: ГГГГ-ММ-ДД ЧЧ:ММ:СС")

    # ======================================================================
    # 6. Color Picker & Palette History
    # ======================================================================
    def _build_color_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Launch card
        c1 = make_card()
        l1 = QHBoxLayout(c1)
        l1.setContentsMargins(16, 14, 16, 14)
        l1.setSpacing(12)

        l1.addWidget(SkeuoIconLabel("pipette", 56))
        info = QVBoxLayout()
        info.setSpacing(3)
        title_line = QHBoxLayout()
        title_line.setSpacing(8)
        t1 = QLabel("Пипетка цвета с лупой 11×11")
        t1.setObjectName("DropTitle")
        title_line.addWidget(t1)
        self.picker_hk_pill = QLabel("")
        self.picker_hk_pill.setObjectName("KbdPill")
        title_line.addWidget(self.picker_hk_pill)
        title_line.addStretch()
        info.addLayout(title_line)

        sub1 = QLabel("Наведите на любой пиксель экрана: ЛКМ копирует HEX, Shift + ЛКМ — RGB.")
        sub1.setObjectName("MutedLabel")
        sub1.setWordWrap(True)
        info.addWidget(sub1)
        l1.addLayout(info, stretch=1)

        self.launch_picker_btn = QPushButton(" Взять цвет")
        self.launch_picker_btn.setObjectName("PrimaryButton")
        bind_icon(self.launch_picker_btn, "pipette", 20, variant="on_accent")
        self.launch_picker_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_picker_btn.clicked.connect(self.pick_color_requested.emit)
        l1.addWidget(self.launch_picker_btn)
        lay.addWidget(c1)

        # Active color breakdown card
        c2 = make_card()
        l2 = QHBoxLayout(c2)
        l2.setContentsMargins(16, 14, 16, 14)
        l2.setSpacing(16)

        self.color_preview = QFrame()
        self.color_preview.setFixedSize(94, 94)
        l2.addWidget(self.color_preview)

        fmts_v = QVBoxLayout()
        fmts_v.setSpacing(8)
        self._color_edits: dict[str, QLineEdit] = {}
        for key, label in (("hex", "HEX"), ("rgb", "RGB"), ("hsl", "HSL")):
            r = QHBoxLayout()
            r.setSpacing(8)
            tl = QLabel(label)
            tl.setObjectName("TagNeutral")
            tl.setFixedWidth(52)
            tl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            r.addWidget(tl)

            ed = QLineEdit()
            ed.setMinimumWidth(0)
            ed.setReadOnly(key != "hex")
            ed.setStyleSheet("font-family: 'Cascadia Mono', Consolas, monospace; font-weight: 600;")
            if key == "hex":
                ed.editingFinished.connect(self._on_manual_hex_edited)
            r.addWidget(ed, stretch=1)
            self._color_edits[key] = ed

            cp = QPushButton("Копия")
            cp.setObjectName("SmallButton")
            cp.setCursor(Qt.CursorShape.PointingHandCursor)
            cp.clicked.connect(lambda _c=False, k=key: self._copy_result(self._color_edits[k].text()))
            r.addWidget(cp)
            fmts_v.addLayout(r)

        l2.addLayout(fmts_v, stretch=1)
        lay.addWidget(c2)

        # Recent picked colors palette
        c3 = make_card()
        l3 = QVBoxLayout(c3)
        l3.setContentsMargins(16, 14, 16, 14)
        l3.setSpacing(10)

        h3 = QHBoxLayout()
        self.palette_title = QLabel("Последние цвета (0)")
        self.palette_title.setObjectName("SectionTitle")
        h3.addWidget(self.palette_title)
        h3.addStretch()

        clear_pal = QPushButton("Очистить")
        clear_pal.setObjectName("SmallButton")
        clear_pal.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_pal.clicked.connect(self._clear_color_history)
        h3.addWidget(clear_pal)
        l3.addLayout(h3)

        self.palette_host = QWidget()
        self.palette_grid = QGridLayout(self.palette_host)
        self.palette_grid.setContentsMargins(0, 0, 0, 0)
        self.palette_grid.setHorizontalSpacing(8)
        self.palette_grid.setVerticalSpacing(8)
        l3.addWidget(self.palette_host)
        lay.addWidget(c3)

        lay.addStretch(1)
        return w

    def _on_manual_hex_edited(self) -> None:
        raw = self._color_edits["hex"].text().strip()
        if raw and not raw.startswith("#"):
            raw = "#" + raw
        col = QColor(raw)
        if col.isValid():
            self._display_selected_color(col, copy=False)

    def _display_selected_color(self, color: QColor, copy: bool = False) -> None:
        self._selected_color = color
        fmts = format_color_formats(color)
        self.color_preview.setStyleSheet(
            f"background-color: {fmts['hex']}; border: 1.5px solid rgba(255, 255, 255, 0.25); border-radius: 12px;"
        )
        for k, val in fmts.items():
            self._color_edits[k].setText(val)
        if copy:
            self._copy_result(fmts["hex"])

    def record_picked_color(self, color: QColor) -> None:
        fmts = format_color_formats(color)
        hx = fmts["hex"].lower()
        lst = [c for c in self.settings.recent_colors if c.lower() != hx]
        lst.insert(0, hx)
        self.settings.recent_colors = lst[:12]
        save_settings(self.settings)
        self._display_selected_color(color, copy=False)
        self._render_color_history()

    def _clear_color_history(self) -> None:
        self.settings.recent_colors = []
        save_settings(self.settings)
        self._render_color_history()

    def _render_color_history(self) -> None:
        while self.palette_grid.count():
            child = self.palette_grid.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        colors = self.settings.recent_colors
        self.palette_title.setText(f"Последние цвета ({len(colors)})")
        if not colors:
            empty = QLabel("Нажмите «Взять цвет с экрана» или глобальную горячую клавишу — сохранённые цвета появятся здесь.")
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            self.palette_grid.addWidget(empty, 0, 0, 1, 4)
            return

        cols = 4
        for idx, hx in enumerate(colors):
            col_obj = QColor(hx)
            lum = 0.299 * col_obj.red() + 0.587 * col_obj.green() + 0.114 * col_obj.blue()
            fg = "#0f172a" if lum > 155 else "#ffffff"
            btn = QPushButton(hx.upper())
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(f"Нажмите, чтобы выбрать и скопировать {hx}")
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hx}; color: {fg}; "
                "border: 1px solid rgba(255,255,255,0.22); border-radius: 8px; "
                "padding: 10px 6px; font-family: 'Cascadia Mono', Consolas, monospace; "
                "font-size: 11.5px; font-weight: 700; }}"
                "QPushButton:hover { border: 2px solid #ffffff; }"
            )
            btn.clicked.connect(lambda _c=False, c=col_obj: self._display_selected_color(c, copy=True))
            self.palette_grid.addWidget(btn, idx // cols, idx % cols)

    # ---------- Settings & Theme Sync ----------
    def sync_from_settings(self) -> None:
        hk = get_hotkey_label(self.settings.picker_hotkey)
        if hk:
            self.picker_hk_pill.setText(hk)
            self.picker_hk_pill.setVisible(True)
        else:
            self.picker_hk_pill.setVisible(False)

    def apply_theme(self, theme_name: str, accent_name: Optional[str] = None) -> None:
        self.ts_refresh_btn.setIcon(get_icon("refresh", 20, theme_name, accent_name))
        if self._last_unified_diff:
            self._run_diff()
