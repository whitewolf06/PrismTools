"""WhiteKit desktop multitool entry point."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.config import APP_NAME, get_assets_dir, load_settings
from app.main_window import MainWindow
from app.styles import get_app_stylesheet, load_legato_fonts


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "WhiteWolf.MediaTools.Desktop.1"
            )
        except Exception:
            pass


def main() -> int:
    _set_windows_app_id()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    load_legato_fonts()

    settings = load_settings()
    app.setStyleSheet(get_app_stylesheet(settings.ui_theme, settings.ui_accent))

    icon_path = get_assets_dir() / "icon.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
