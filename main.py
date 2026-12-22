"""PrismTools desktop multitool entry point with single-instance guard."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from app.config import (
    APP_NAME, DEV_MODE, get_assets_dir, get_settings_path, load_settings, safe_is_file, save_settings,
)
from app.i18n import install_qt_i18n_hooks, set_language
from app.main_window import MainWindow
from app.styles import build_app_palette, get_app_stylesheet, load_legato_fonts

_INSTANCE_KEY = "WhiteWolf_PrismTools_SingleInstance_v1" + ("_dev" if DEV_MODE else "")


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "WhiteWolf.MediaTools.Desktop.1" + (".Dev" if DEV_MODE else "")
            )
        except Exception:
            pass


def _notify_running_instance() -> bool:
    """If WhiteKit is already running, ask it to show its window and return True."""
    sock = QLocalSocket()
    sock.connectToServer(_INSTANCE_KEY)
    if sock.waitForConnected(250):
        sock.write(b"SHOW\n")
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def _start_instance_server(window: MainWindow) -> QLocalServer:
    QLocalServer.removeServer(_INSTANCE_KEY)
    server = QLocalServer(window)

    def _on_new_connection() -> None:
        while server.hasPendingConnections():
            client = server.nextPendingConnection()
            if client is not None:
                client.waitForReadyRead(150)
                client.readAll()
                client.close()
                client.deleteLater()
                window._restore_from_tray()

    server.newConnection.connect(_on_new_connection)
    server.listen(_INSTANCE_KEY)
    return server


def main() -> int:
    _set_windows_app_id()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")

    # Prevent duplicate instances in tray (which would steal global hotkeys from each other)
    if _notify_running_instance():
        return 0

    load_legato_fonts()
    install_qt_i18n_hooks()
    settings = load_settings()
    if DEV_MODE and not safe_is_file(get_settings_path()):
        save_settings(settings)
    set_language(settings.ui_language)
    app.setPalette(build_app_palette(settings.ui_theme, settings.ui_accent))

    icon_path = get_assets_dir() / "icon.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    holder: dict[str, object] = {"win": None, "server": None}

    def _spawn_window(prompt_workspace: bool = True, restore_geom=None, open_appearance: bool = False) -> MainWindow:
        w = MainWindow(prompt_workspace=prompt_workspace)
        if restore_geom is not None:
            w.setGeometry(restore_geom)
        if open_appearance:
            w.navigate_to("settings")
            w.settings_page.focus_section("appearance")
        w.language_reload_requested.connect(_reload_for_language)
        holder["win"] = w
        w.show()
        if open_appearance:
            w.toasts.show_toast("Язык интерфейса изменён", kind="success", duration_ms=2600)
        return w

    def _reload_for_language() -> None:
        old_win = holder.get("win")
        geom = old_win.geometry() if isinstance(old_win, MainWindow) else None
        if isinstance(old_win, MainWindow):
            old_win.prepare_for_reload()
            old_win.close()
            old_win.deleteLater()
        fresh = load_settings()
        set_language(fresh.ui_language)
        _spawn_window(prompt_workspace=False, restore_geom=geom, open_appearance=True)

    window = _spawn_window(prompt_workspace=True)
    server = QLocalServer()
    QLocalServer.removeServer(_INSTANCE_KEY)

    def _on_new_connection() -> None:
        while server.hasPendingConnections():
            client = server.nextPendingConnection()
            if client is not None:
                client.waitForReadyRead(150)
                client.readAll()
                client.close()
                client.deleteLater()
                cur = holder.get("win")
                if isinstance(cur, MainWindow):
                    cur._restore_from_tray()

    server.newConnection.connect(_on_new_connection)
    server.listen(_INSTANCE_KEY)
    holder["server"] = server
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
