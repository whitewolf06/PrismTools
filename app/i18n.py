"""Lightweight RU/EN localization engine with OS auto-detection and PySide6 UI hooks.

Rules:
- Language preference: "auto" | "ru" | "en".
- When "auto": Russian ("ru") if Windows/Qt locale is Russian; English ("en") for all other locales.
- Zero overhead when language is Russian; zero idle CPU.
"""

from __future__ import annotations

import ctypes
import locale
import re
import sys
from typing import Any

from PySide6.QtCore import QLocale

from .i18n_en import EN_EXACT, EN_PATTERNS

LANGUAGE_OPTIONS: list[tuple[str, str]] = [
    ("auto", "Авто (ОС)"),
    ("ru", "Русский"),
    ("en", "English"),
]

_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_current_lang: str = "ru"
_hooks_installed: bool = False


def detect_system_language() -> str:
    """Return 'ru' if the OS locale is Russian, otherwise 'en'."""
    # 1. Windows UI language (most accurate for Windows display language)
    if sys.platform == "win32":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            # Primary language ID is lower 10 bits; 0x19 == LANG_RUSSIAN
            if (int(lang_id) & 0x3FF) == 0x19:
                return "ru"
            if lang_id:
                return "en"
        except Exception:
            pass

    # 2. Qt system locale
    try:
        qloc = QLocale.system().name().lower()
        if qloc.startswith("ru"):
            return "ru"
        if qloc:
            return "en"
    except Exception:
        pass

    # 3. Python locale fallback
    try:
        loc = (locale.getlocale()[0] or "").lower()
        if loc.startswith("ru") or "russian" in loc:
            return "ru"
    except Exception:
        pass

    return "en"


def resolve_language(pref: str) -> str:
    """Resolve user preference ('auto' | 'ru' | 'en') to effective code ('ru' | 'en')."""
    clean = (pref or "auto").strip().lower()
    if clean == "ru":
        return "ru"
    if clean == "en":
        return "en"
    return detect_system_language()


def set_language(pref: str) -> str:
    """Set active language ('auto' | 'ru' | 'en') and return resolved code ('ru' | 'en')."""
    global _current_lang
    _current_lang = resolve_language(pref)
    return _current_lang


def get_language() -> str:
    """Return active effective language code ('ru' or 'en')."""
    return _current_lang


def tr(text: str) -> str:
    """Translate a canonical Russian UI string into the active language (preserving leading/trailing spaces)."""
    if _current_lang == "ru" or not text or not isinstance(text, str):
        return text
    if not _CYRILLIC_RE.search(text):
        return text

    # Preserve exact leading/trailing spaces and collapsible chevron prefixes (e.g. " Обзор", "▸  ...")
    lead_len = len(text) - len(text.lstrip(" "))
    trail_len = len(text) - len(text.rstrip(" "))
    lead = text[:lead_len] if lead_len else ""
    trail = text[len(text) - trail_len :] if trail_len else ""
    core = text[lead_len : (len(text) - trail_len if trail_len else len(text))]

    for prefix in ("▸  ", "▾  ", "▸ ", "▾ "):
        if core.startswith(prefix):
            return f"{lead}{prefix}{tr(core[len(prefix):])}{trail}"

    # 1. Exact dictionary lookup
    hit = EN_EXACT.get(core)
    if hit is not None:
        return f"{lead}{hit}{trail}"

    # 2. Dynamic pattern lookup
    for pat, repl in EN_PATTERNS:
        m = pat.match(core)
        if m:
            translated = repl(m) if callable(repl) else m.expand(repl)  # type: ignore[arg-type]
            return f"{lead}{translated}{trail}"

    # 3. Safe multi-line fallback: translate line by line if lines are individually known
    if "\n" in core:
        lines = core.split("\n")
        tr_lines = [tr(ln) for ln in lines]
        if tr_lines != lines:
            return f"{lead}{chr(10).join(tr_lines)}{trail}"

    # 4. Safe HTML snippet fallback (e.g., Dev Pocket diff identical message)
    if "Различий не найдено — оба блока полностью совпадают." in core:
        return f"{lead}{core.replace('Различий не найдено — оба блока полностью совпадают.', 'No differences found — both blocks are identical.')}{trail}"

    return text


def _escape_qt_mnemonic(text: str) -> str:
    """Escape literal ' & ' to ' && ' for Qt buttons/actions so '&' renders instead of an underline."""
    if " & " in text:
        return text.replace(" & ", " && ")
    return text


def _wrap_first_str_arg(cls: Any, method_name: str, arg_index: int = 0, escape_amp: bool = False) -> None:
    orig = getattr(cls, method_name)

    def _wrapped(self: Any, *args: Any, **kwargs: Any) -> Any:
        if _current_lang != "ru":
            if len(args) > arg_index and isinstance(args[arg_index], str):
                lst = list(args)
                val = tr(lst[arg_index])
                lst[arg_index] = _escape_qt_mnemonic(val) if escape_amp else val
                args = tuple(lst)
        return orig(self, *args, **kwargs)

    setattr(cls, method_name, _wrapped)


def _wrap_init_str(cls: Any, escape_amp: bool = False) -> None:
    orig = cls.__init__

    def _wrapped(self: Any, *args: Any, **kwargs: Any) -> Any:
        if _current_lang != "ru" and args:
            lst = list(args)
            if isinstance(lst[0], str):
                val = tr(lst[0])
                lst[0] = _escape_qt_mnemonic(val) if escape_amp else val
            elif len(lst) >= 2 and isinstance(lst[1], str):
                val = tr(lst[1])
                lst[1] = _escape_qt_mnemonic(val) if escape_amp else val
            args = tuple(lst)
        return orig(self, *args, **kwargs)

    cls.__init__ = _wrapped


def _wrap_combo_add(cls: Any, method_name: str, str_pos_no_icon: int = 0) -> None:
    orig = getattr(cls, method_name)

    def _wrapped(self: Any, *args: Any, **kwargs: Any) -> Any:
        if _current_lang != "ru" and args:
            lst = list(args)
            if len(lst) > str_pos_no_icon and isinstance(lst[str_pos_no_icon], str):
                lst[str_pos_no_icon] = tr(lst[str_pos_no_icon])
            elif len(lst) > str_pos_no_icon + 1 and isinstance(lst[str_pos_no_icon + 1], str):
                lst[str_pos_no_icon + 1] = tr(lst[str_pos_no_icon + 1])
            args = tuple(lst)
        return orig(self, *args, **kwargs)

    setattr(cls, method_name, _wrapped)


def install_qt_i18n_hooks() -> None:
    """Install lightweight PySide6 UI text hooks once at application startup.

    Translates only UI chrome (labels, buttons, tooltips, titles, placeholders, combo items,
    tabs, headers, dialogs) — never user-entered inputs (`QLineEdit.setText` / `QTextEdit`).
    """
    global _hooks_installed
    if _hooks_installed:
        return
    _hooks_installed = True

    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (
        QAbstractButton,
        QCheckBox,
        QComboBox,
        QFileDialog,
        QGroupBox,
        QLabel,
        QLineEdit,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QRadioButton,
        QSystemTrayIcon,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTextEdit,
        QWidget,
    )

    # Constructors taking a label string
    for cls in (QLabel, QGroupBox, QTableWidgetItem):
        _wrap_init_str(cls, escape_amp=False)
    for cls in (QPushButton, QCheckBox, QRadioButton, QAction):
        _wrap_init_str(cls, escape_amp=True)

    # Setters for UI chrome (never QLineEdit.setText / QPlainTextEdit.setPlainText!)
    _wrap_first_str_arg(QLabel, "setText", 0)
    _wrap_first_str_arg(QAbstractButton, "setText", 0, escape_amp=True)
    _wrap_first_str_arg(QWidget, "setWindowTitle", 0)
    _wrap_first_str_arg(QWidget, "setToolTip", 0)
    _wrap_first_str_arg(QLineEdit, "setPlaceholderText", 0)
    _wrap_first_str_arg(QPlainTextEdit, "setPlaceholderText", 0)
    _wrap_first_str_arg(QTextEdit, "setPlaceholderText", 0)
    _wrap_first_str_arg(QAction, "setText", 0, escape_amp=True)
    _wrap_first_str_arg(QAction, "setToolTip", 0)
    _wrap_first_str_arg(QGroupBox, "setTitle", 0)
    _wrap_first_str_arg(QTableWidgetItem, "setText", 0)
    _wrap_first_str_arg(QSystemTrayIcon, "setToolTip", 0)

    # QSystemTrayIcon.showMessage(title, msg, ...)
    orig_show_msg = QSystemTrayIcon.showMessage

    def _wrapped_show_msg(self: Any, *args: Any, **kwargs: Any) -> Any:
        if _current_lang != "ru" and args:
            lst = list(args)
            if len(lst) >= 1 and isinstance(lst[0], str):
                lst[0] = tr(lst[0])
            if len(lst) >= 2 and isinstance(lst[1], str):
                lst[1] = tr(lst[1])
            args = tuple(lst)
        return orig_show_msg(self, *args, **kwargs)

    QSystemTrayIcon.showMessage = _wrapped_show_msg  # type: ignore[method-assign]

    # QComboBox items
    _wrap_combo_add(QComboBox, "addItem", 0)
    _wrap_combo_add(QComboBox, "insertItem", 1)
    _wrap_first_str_arg(QComboBox, "setItemText", 1)

    # QTabWidget tabs
    _wrap_combo_add(QTabWidget, "addTab", 1)
    _wrap_first_str_arg(QTabWidget, "setTabText", 1)

    # QTableWidget headers
    orig_hdr = QTableWidget.setHorizontalHeaderLabels

    def _wrapped_hdr(self: Any, labels: Any) -> Any:
        if _current_lang != "ru" and isinstance(labels, (list, tuple)):
            labels = [tr(x) if isinstance(x, str) else x for x in labels]
        return orig_hdr(self, labels)

    QTableWidget.setHorizontalHeaderLabels = _wrapped_hdr  # type: ignore[method-assign]

    # Static QMessageBox helpers
    for fn_name in ("information", "warning", "critical", "question"):
        orig_mb = getattr(QMessageBox, fn_name)

        def _make_mb(fn: Any):
            def _wrapped_mb(parent: Any, title: Any, text: Any, *args: Any, **kwargs: Any) -> Any:
                if _current_lang != "ru":
                    if isinstance(title, str):
                        title = tr(title)
                    if isinstance(text, str):
                        text = tr(text)
                return fn(parent, title, text, *args, **kwargs)

            return staticmethod(_wrapped_mb)

        setattr(QMessageBox, fn_name, _make_mb(orig_mb))

    # Static QFileDialog helpers (caption + filter)
    for fn_name, has_filter in (
        ("getOpenFileName", True),
        ("getOpenFileNames", True),
        ("getSaveFileName", True),
        ("getExistingDirectory", False),
    ):
        orig_fd = getattr(QFileDialog, fn_name)

        def _make_fd(fn: Any, filt: bool):
            def _wrapped_fd(*args: Any, **kwargs: Any) -> Any:
                if _current_lang != "ru" and args:
                    lst = list(args)
                    if len(lst) >= 2 and isinstance(lst[1], str):
                        lst[1] = tr(lst[1])
                    if filt and len(lst) >= 4 and isinstance(lst[3], str):
                        lst[3] = tr(lst[3])
                    args = tuple(lst)
                return fn(*args, **kwargs)

            return staticmethod(_wrapped_fd)

        setattr(QFileDialog, fn_name, _make_fd(orig_fd, has_filter))
