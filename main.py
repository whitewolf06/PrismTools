"""PrismTools desktop multitool entry point with single-instance guard."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from app.config import APP_NAME, get_assets_dir, load_settings
from app.main_window import MainWindow
from app.styles import build_app_palette, get_app_stylesheet, load_legato_fonts

_INSTANCE_KEY = "WhiteWolf_PrismTools_SingleInstance_v1"


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "WhiteWolf.MediaTools.Desktop.1"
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
    settings = load_settings()
    app.setPalette(build_app_palette(settings.ui_theme, settings.ui_accent))
    app.setStyleSheet(get_app_stylesheet(settings.ui_theme, settings.ui_accent))

    icon_path = get_assets_dir() / "icon.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    _start_instance_server(window)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
