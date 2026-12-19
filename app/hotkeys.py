"""Zero-dependency Windows global hotkeys via Win32 RegisterHotKey + Qt native event filter."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
from typing import Optional

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QApplication

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

VK_SNAPSHOT = 0x2C  # PrintScreen
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79

# Preset options: (key_id, label, modifiers, virtual_key)
AREA_HOTKEY_PRESETS: list[tuple[str, str, int, int]] = [
    ("alt+shift+s", "Alt + Shift + S", MOD_ALT | MOD_SHIFT, ord("S")),
    ("ctrl+alt+s", "Ctrl + Alt + S", MOD_CONTROL | MOD_ALT, ord("S")),
    ("printscreen", "PrintScreen", 0, VK_SNAPSHOT),
    ("ctrl+shift+1", "Ctrl + Shift + 1", MOD_CONTROL | MOD_SHIFT, ord("1")),
    ("f9", "F9", 0, VK_F9),
    ("none", "Отключено", 0, 0),
]

FULL_HOTKEY_PRESETS: list[tuple[str, str, int, int]] = [
    ("alt+shift+f", "Alt + Shift + F", MOD_ALT | MOD_SHIFT, ord("F")),
    ("ctrl+alt+f", "Ctrl + Alt + F", MOD_CONTROL | MOD_ALT, ord("F")),
    ("ctrl+printscreen", "Ctrl + PrintScreen", MOD_CONTROL, VK_SNAPSHOT),
    ("ctrl+shift+2", "Ctrl + Shift + 2", MOD_CONTROL | MOD_SHIFT, ord("2")),
    ("f10", "F10", 0, VK_F10),
    ("none", "Отключено", 0, 0),
]

PICKER_HOTKEY_PRESETS: list[tuple[str, str, int, int]] = [
    ("alt+shift+c", "Alt + Shift + C", MOD_ALT | MOD_SHIFT, ord("C")),
    ("ctrl+alt+c", "Ctrl + Alt + C", MOD_CONTROL | MOD_ALT, ord("C")),
    ("ctrl+shift+3", "Ctrl + Shift + 3", MOD_CONTROL | MOD_SHIFT, ord("3")),
    ("f8", "F8", 0, VK_F8),
    ("none", "Отключено", 0, 0),
]

REC_HOTKEY_PRESETS: list[tuple[str, str, int, int]] = [
    ("alt+shift+r", "Alt + Shift + R", MOD_ALT | MOD_SHIFT, ord("R")),
    ("ctrl+alt+r", "Ctrl + Alt + R", MOD_CONTROL | MOD_ALT, ord("R")),
    ("ctrl+shift+4", "Ctrl + Shift + 4", MOD_CONTROL | MOD_SHIFT, ord("4")),
    ("f7", "F7", 0, VK_F7),
    ("none", "Отключено", 0, 0),
]

ALL_PRESETS_MAP: dict[str, tuple[str, int, int]] = {
    key: (label, mod, vk)
    for key, label, mod, vk in (
        AREA_HOTKEY_PRESETS + FULL_HOTKEY_PRESETS + PICKER_HOTKEY_PRESETS + REC_HOTKEY_PRESETS
    )
}


def get_hotkey_label(key_id: str) -> str:
    info = ALL_PRESETS_MAP.get(key_id)
    if not info or key_id == "none":
        return ""
    return info[0]


class _WinHotkeyEventFilter(QAbstractNativeEventFilter):
    """Intercept Win32 WM_HOTKEY messages directly from Qt's Windows message queue."""

    def __init__(self, callback) -> None:
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, eventType, message):  # noqa: N802
        if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    self._callback(int(msg.wParam))
                    return True, 0
            except Exception:
                pass
        return False, 0


class GlobalHotkeyManager(QObject):
    """Register and dispatch Windows global hotkeys with zero polling overhead."""

    triggered = Signal(str)  # action_name ("area" | "full")

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._id_to_action: dict[int, str] = {}
        self._action_to_id: dict[str, int] = {}
        self._next_id = 4201
        self._filter: Optional[_WinHotkeyEventFilter] = None
        self._user32 = ctypes.WinDLL("user32", use_last_error=True) if sys.platform == "win32" else None

        app = QApplication.instance()
        if sys.platform == "win32" and app is not None:
            self._filter = _WinHotkeyEventFilter(self._on_wm_hotkey)
            app.installNativeEventFilter(self._filter)

    def _on_wm_hotkey(self, hotkey_id: int) -> None:
        action = self._id_to_action.get(hotkey_id)
        if action:
            self.triggered.emit(action)

    def register_action(self, action: str, preset_key: str) -> tuple[bool, str]:
        """Register (or unregister) a global hotkey for an action. Returns (ok, status_text)."""
        self.unregister_action(action)

        if preset_key == "none" or preset_key not in ALL_PRESETS_MAP:
            return True, "Отключено"

        if self._user32 is None:
            return False, "Недоступно"

        label, modifiers, vk = ALL_PRESETS_MAP[preset_key]
        if vk == 0:
            return True, "Отключено"

        hk_id = self._next_id
        self._next_id += 1
        ok = bool(self._user32.RegisterHotKey(None, hk_id, modifiers | MOD_NOREPEAT, vk))
        if ok:
            self._id_to_action[hk_id] = action
            self._action_to_id[action] = hk_id
            return True, f"Активна ({label})"

        err = ctypes.get_last_error()
        if err == 1409:  # ERROR_HOTKEY_ALREADY_REGISTERED
            return False, "Занята другой программой или 2-й копией в трее"
        return False, f"Не удалось назначить (код {err})"

    def unregister_action(self, action: str) -> None:
        hk_id = self._action_to_id.pop(action, None)
        if hk_id is not None:
            self._id_to_action.pop(hk_id, None)
            if self._user32 is not None:
                try:
                    self._user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass

    def unregister_all(self) -> None:
        for action in list(self._action_to_id.keys()):
            self.unregister_action(action)
        app = QApplication.instance()
        if self._filter is not None and app is not None:
            try:
                app.removeNativeEventFilter(self._filter)
            except Exception:
                pass
            self._filter = None
