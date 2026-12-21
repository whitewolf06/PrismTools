"""Branded Dark-First Windows Installer & Uninstaller for PrismTools.

Features:
- Modern matte PrismTools / ShiftApp UI with SilkHeroBanner + 3D Optical Prism icon.
- Single-screen configuration (install dir, workspace dir, shortcuts, Windows autostart).
- Per-user install in %LOCALAPPDATA%\\Programs\\PrismTools (no UAC elevation required).
- Preserves existing user settings.json on upgrades.
- Registers cleanly in Windows Installed Apps (HKCU Uninstall key) with `--uninstall` mode.
- Works both bundled via PyInstaller (embedded payload.zip) and from repo dev tree for UI preview.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import winreg
import zipfile
from pathlib import Path
from typing import Optional

# Allow importing app.styles / app.config when running from repo or PyInstaller bundle
_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_NAME, APP_VERSION, get_default_workspace_root
from app.i18n import get_language, install_qt_i18n_hooks, set_language, tr
from app.icons import SkeuoIconLabel, set_icon_theme
from app.styles import (
    SilkHeroBanner,
    apply_windows_titlebar_theme,
    build_app_palette,
    get_app_stylesheet,
    load_legato_fonts,
    make_card,
    make_divider,
)

PUBLISHER = "WhiteWolf"
UNINSTALL_REG_PATH = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return _REPO_ROOT


def _find_payload_zip() -> Optional[Path]:
    for candidate in (
        _resource_root() / "payload.zip",
        _REPO_ROOT / "build" / "payload.zip",
        _REPO_ROOT / "dist" / "payload.zip",
    ):
        if candidate.is_file():
            return candidate
    return None


def _default_install_dir() -> Path:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app) / "Programs" / APP_NAME


def _create_windows_shortcut(lnk_path: Path, target_exe: Path, icon_path: Path, desc: str) -> None:
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{str(lnk_path).replace(chr(39), chr(39)*2)}'); "
        f"$s.TargetPath = '{str(target_exe).replace(chr(39), chr(39)*2)}'; "
        f"$s.WorkingDirectory = '{str(target_exe.parent).replace(chr(39), chr(39)*2)}'; "
        f"$s.IconLocation = '{str(icon_path).replace(chr(39), chr(39)*2)}'; "
        f"$s.Description = '{desc.replace(chr(39), chr(39)*2)}'; "
        "$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=15,
        check=False,
    )


def _stop_running_app() -> None:
    if sys.platform != "win32":
        return
    subprocess.run(
        ["taskkill", "/F", "/IM", f"{APP_NAME}.exe"],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=8,
        check=False,
    )


class _InstallWorker(QThread):
    progress = Signal(int, str)
    finished_install = Signal(bool, str, str)  # ok, message, exe_path

    def __init__(
        self,
        install_dir: Path,
        workspace_dir: Path,
        create_desktop: bool,
        create_start_menu: bool,
        enable_autostart: bool,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.install_dir = install_dir
        self.workspace_dir = workspace_dir
        self.create_desktop = create_desktop
        self.create_start_menu = create_start_menu
        self.enable_autostart = enable_autostart

    def run(self) -> None:
        try:
            payload_zip = _find_payload_zip()
            if payload_zip is None:
                self.finished_install.emit(
                    False,
                    "Не найден архив payload.zip. Соберите релиз через scripts/build_release.ps1.",
                    "",
                )
                return

            self.progress.emit(6, f"Останавливаем запущенный {APP_NAME}…")
            _stop_running_app()

            # Preserve existing user settings.json on upgrade
            existing_settings: Optional[bytes] = None
            settings_dst = self.install_dir / "settings.json"
            if settings_dst.is_file():
                try:
                    existing_settings = settings_dst.read_bytes()
                except OSError:
                    existing_settings = None

            self.install_dir.mkdir(parents=True, exist_ok=True)
            self.progress.emit(12, "Распаковываем файлы приложения…")

            with zipfile.ZipFile(payload_zip, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, member in enumerate(members):
                    zf.extract(member, self.install_dir)
                    if idx % 8 == 0 or idx == total - 1:
                        pct = 12 + int(((idx + 1) / total) * 68)
                        self.progress.emit(pct, f"Копирование: {Path(member.filename).name}")

            # Restore settings.json or seed workspace_root on clean install
            self.progress.emit(84, "Настраиваем рабочую папку…")
            self.workspace_dir.mkdir(parents=True, exist_ok=True)
            if existing_settings is not None:
                settings_dst.write_bytes(existing_settings)
            else:
                init_cfg = {
                    "workspace_root": str(self.workspace_dir),
                    "workspace_configured": True,
                }
                settings_dst.write_text(json.dumps(init_cfg, ensure_ascii=False, indent=2), encoding="utf-8")

            # Copy self as uninstaller when frozen
            exe_path = self.install_dir / f"{APP_NAME}.exe"
            icon_path = self.install_dir / "assets" / "icon.ico"
            if not icon_path.is_file():
                icon_path = exe_path

            uninstaller_path = self.install_dir / f"Uninstall-{APP_NAME}.exe"
            if getattr(sys, "frozen", False):
                try:
                    shutil.copy2(sys.executable, uninstaller_path)
                except OSError:
                    pass

            # Create shortcuts
            self.progress.emit(90, "Создаём ярлыки…")
            if self.create_desktop:
                desktop = Path.home() / "Desktop"
                if desktop.is_dir():
                    _create_windows_shortcut(
                        desktop / f"{APP_NAME}.lnk",
                        exe_path,
                        icon_path,
                        f"{APP_NAME} — быстрый настольный мультитул" if get_language() == "ru" else f"{APP_NAME} — fast desktop multitool",
                    )

            if self.create_start_menu:
                appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
                start_dir = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME
                _create_windows_shortcut(
                    start_dir / f"{APP_NAME}.lnk",
                    exe_path,
                    icon_path,
                    f"{APP_NAME} — быстрый настольный мультитул",
                )

            # Register autostart if requested
            self.progress.emit(95, "Регистрируем приложение в Windows…")
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH) as rk:
                    if self.enable_autostart:
                        winreg.SetValueEx(rk, APP_NAME, 0, winreg.REG_SZ, f'"{exe_path}"')
                    else:
                        try:
                            winreg.DeleteValue(rk, APP_NAME)
                        except FileNotFoundError:
                            pass
            except OSError:
                pass

            # Register in Installed Apps (HKCU Uninstall)
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH) as uk:
                    winreg.SetValueEx(uk, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
                    winreg.SetValueEx(uk, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
                    winreg.SetValueEx(uk, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
                    winreg.SetValueEx(uk, "InstallLocation", 0, winreg.REG_SZ, str(self.install_dir))
                    winreg.SetValueEx(uk, "DisplayIcon", 0, winreg.REG_SZ, str(icon_path))
                    if uninstaller_path.is_file():
                        winreg.SetValueEx(
                            uk,
                            "UninstallString",
                            0,
                            winreg.REG_SZ,
                            f'"{uninstaller_path}" --uninstall',
                        )
                    winreg.SetValueEx(uk, "NoModify", 0, winreg.REG_DWORD, 1)
                    winreg.SetValueEx(uk, "NoRepair", 0, winreg.REG_DWORD, 1)
            except OSError:
                pass

            self.progress.emit(100, "Установка завершена!")
            self.finished_install.emit(True, f"{APP_NAME} v{APP_VERSION} успешно установлен!", str(exe_path))
        except Exception as exc:
            self.finished_install.emit(False, f"Ошибка установки: {exc}", "")


class _UninstallWorker(QThread):
    progress = Signal(int, str)
    finished_uninstall = Signal(bool, str)

    def __init__(self, install_dir: Path, parent=None) -> None:
        super().__init__(parent)
        self.install_dir = install_dir

    def run(self) -> None:
        try:
            self.progress.emit(15, f"Останавливаем {APP_NAME}…")
            _stop_running_app()

            self.progress.emit(40, "Удаляем ярлыки и автозапуск…")
            desktop_lnk = Path.home() / "Desktop" / f"{APP_NAME}.lnk"
            if desktop_lnk.is_file():
                desktop_lnk.unlink(missing_ok=True)

            appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
            start_dir = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME
            if start_dir.is_dir():
                shutil.rmtree(start_dir, ignore_errors=True)

            for reg_path, value_name in ((RUN_REG_PATH, APP_NAME),):
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as k:
                        winreg.DeleteValue(k, value_name)
                except OSError:
                    pass

            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG_PATH)
            except OSError:
                pass

            self.progress.emit(75, "Удаляем файлы программы (ваши медиафайлы не трогаем)…")
            if self.install_dir.is_dir():
                for child in list(self.install_dir.iterdir()):
                    if child.name.lower() == f"uninstall-{APP_NAME.lower()}.exe":
                        continue
                    try:
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
                    except OSError:
                        pass

            self.progress.emit(100, "Удаление завершено!")
            self.finished_uninstall.emit(
                True,
                f"{APP_NAME} удалён. Ваши скриншоты, видео и аудиофайлы в рабочей папке сохранены.",
            )
        except Exception as exc:
            self.finished_uninstall.emit(False, f"Ошибка удаления: {exc}")


class PrismInstallerWindow(QWidget):
    """Sleek branded Dark-First Setup Wizard for PrismTools."""

    def __init__(self, uninstall_mode: bool = False) -> None:
        super().__init__()
        self._uninstall_mode = uninstall_mode
        self._installed_exe: str = ""
        self._worker: Optional[QThread] = None

        self.setWindowTitle(f"Установка {APP_NAME} v{APP_VERSION}" if not uninstall_mode else f"Удаление {APP_NAME}")
        self.setFixedSize(620, 520)

        ico = _resource_root() / "assets" / "icon.ico"
        if ico.is_file():
            self.setWindowIcon(QIcon(str(ico)))

        self._build_ui()
        apply_windows_titlebar_theme(self, True)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(14)

        # 1. Atmospheric Branded Hero Header
        hero = SilkHeroBanner()
        hero.set_theme("dark", "mint")
        hero.setMinimumHeight(112)
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(20, 18, 20, 18)
        hl.setSpacing(16)

        hl.addWidget(SkeuoIconLabel("brand", 64))

        tv = QVBoxLayout()
        tv.setSpacing(4)
        title = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        title.setObjectName("HeroTitle")
        tv.addWidget(title)

        sub_txt = (
            "Удаление приложения (ваши скриншоты, видео и аудиофайлы останутся нетронутыми)."
            if self._uninstall_mode
            else "Быстрый настольный мультитул: скриншоты, запись экрана со звуком, загрузчик, MP3, изображения и Dev-карман."
        )
        sub = QLabel(sub_txt)
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        tv.addWidget(sub)
        hl.addLayout(tv, stretch=1)
        outer.addWidget(hero)

        # 2. Stacked Wizard Pages (Config -> Progress -> Done)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_config_page())
        self.stack.addWidget(self._build_progress_page())
        self.stack.addWidget(self._build_done_page())
        outer.addWidget(self.stack, stretch=1)

    def _build_config_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        card = make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(11)

        if self._uninstall_mode:
            lbl = QLabel(f"Удалить {APP_NAME} с этого компьютера?")
            lbl.setObjectName("DropTitle")
            cl.addWidget(lbl)
            desc = QLabel(
                "Будут удалены исполняемые файлы программы, ярлыки и запись в автозапуске. "
                "Ваша рабочая папка с сохранёнными файлами не будет затронута."
            )
            desc.setObjectName("MutedLabel")
            desc.setWordWrap(True)
            cl.addWidget(desc)
            cl.addStretch(1)
        else:
            default_dir = _default_install_dir()
            is_upgrade = (default_dir / f"{APP_NAME}.exe").is_file()

            l1 = QLabel("Папка установки программы")
            l1.setObjectName("SectionTitle")
            cl.addWidget(l1)

            r1 = QHBoxLayout()
            r1.setSpacing(8)
            self.install_dir_edit = QLineEdit(str(default_dir))
            self.install_dir_edit.setMinimumWidth(0)
            r1.addWidget(self.install_dir_edit, stretch=1)
            b1 = QPushButton("Обзор…")
            b1.setObjectName("SmallButton")
            b1.setCursor(Qt.CursorShape.PointingHandCursor)
            b1.clicked.connect(self._pick_install_dir)
            r1.addWidget(b1)
            cl.addLayout(r1)

            l2 = QLabel("Рабочая папка для скриншотов, записей и загрузок")
            l2.setObjectName("SectionTitle")
            cl.addWidget(l2)

            r2 = QHBoxLayout()
            r2.setSpacing(8)
            self.ws_dir_edit = QLineEdit(get_default_workspace_root())
            self.ws_dir_edit.setMinimumWidth(0)
            r2.addWidget(self.ws_dir_edit, stretch=1)
            b2 = QPushButton("Обзор…")
            b2.setObjectName("SmallButton")
            b2.setCursor(Qt.CursorShape.PointingHandCursor)
            b2.clicked.connect(self._pick_ws_dir)
            r2.addWidget(b2)
            cl.addLayout(r2)

            cl.addWidget(make_divider())

            self.cb_desktop = QCheckBox("Создать ярлык на рабочем столе")
            self.cb_desktop.setChecked(True)
            cl.addWidget(self.cb_desktop)

            self.cb_start = QCheckBox("Добавить ярлык в меню «Пуск»")
            self.cb_start.setChecked(True)
            cl.addWidget(self.cb_start)

            self.cb_autostart = QCheckBox(f"Запускать {APP_NAME} вместе с Windows (в системном трее)")
            self.cb_autostart.setChecked(False)
            cl.addWidget(self.cb_autostart)

            if is_upgrade:
                note = QLabel("Обнаружена существующая установка — ваши настройки settings.json будут сохранены.")
                note.setObjectName("TagOk")
                cl.addWidget(note, alignment=Qt.AlignmentFlag.AlignLeft)

        lay.addWidget(card, stretch=1)

        # Footer action buttons
        foot = QHBoxLayout()
        foot.setSpacing(8)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("GhostButton")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.close)
        foot.addWidget(cancel_btn)
        foot.addStretch()

        if self._uninstall_mode:
            act_btn = QPushButton(f"Удалить {APP_NAME}")
            act_btn.setObjectName("DangerButton")
            act_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            act_btn.clicked.connect(self._start_uninstall)
        else:
            is_upg = (_default_install_dir() / f"{APP_NAME}.exe").is_file()
            act_btn = QPushButton(f"Обновить {APP_NAME}" if is_upg else f"Установить {APP_NAME}")
            act_btn.setObjectName("PrimaryButton")
            act_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            act_btn.clicked.connect(self._start_install)
        foot.addWidget(act_btn)
        lay.addLayout(foot)
        return page

    def _build_progress_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)

        card = make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 32, 20, 32)
        cl.setSpacing(14)

        self.prog_title = QLabel(f"Устанавливаем {APP_NAME}…")
        self.prog_title.setObjectName("DropTitle")
        cl.addWidget(self.prog_title)

        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setTextVisible(False)
        cl.addWidget(self.prog_bar)

        self.prog_status = QLabel("Подготовка…")
        self.prog_status.setObjectName("MutedLabel")
        cl.addWidget(self.prog_status)
        cl.addStretch(1)

        lay.addWidget(card, stretch=1)
        return page

    def _build_done_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        card = make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 28, 20, 24)
        cl.setSpacing(10)

        self.done_badge = QLabel("✓ Готово")
        self.done_badge.setObjectName("TagOk")
        cl.addWidget(self.done_badge, alignment=Qt.AlignmentFlag.AlignLeft)

        self.done_title = QLabel("")
        self.done_title.setObjectName("DropTitle")
        self.done_title.setWordWrap(True)
        cl.addWidget(self.done_title)

        self.done_sub = QLabel("")
        self.done_sub.setObjectName("MutedLabel")
        self.done_sub.setWordWrap(True)
        cl.addWidget(self.done_sub)
        cl.addStretch(1)
        lay.addWidget(card, stretch=1)

        foot = QHBoxLayout()
        foot.addStretch()
        self.launch_btn = QPushButton(f"Запустить {APP_NAME}")
        self.launch_btn.setObjectName("PrimaryButton")
        self.launch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_btn.clicked.connect(self._launch_and_close)
        foot.addWidget(self.launch_btn)

        close_btn = QPushButton("Закрыть")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        foot.addWidget(close_btn)
        lay.addLayout(foot)
        return page

    def _pick_install_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Выберите папку установки", self.install_dir_edit.text())
        if chosen:
            self.install_dir_edit.setText(chosen)

    def _pick_ws_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Выберите рабочую папку", self.ws_dir_edit.text())
        if chosen:
            self.ws_dir_edit.setText(chosen)

    def _start_install(self) -> None:
        self.stack.setCurrentIndex(1)
        w = _InstallWorker(
            install_dir=Path(self.install_dir_edit.text().strip() or str(_default_install_dir())),
            workspace_dir=Path(self.ws_dir_edit.text().strip() or get_default_workspace_root()),
            create_desktop=self.cb_desktop.isChecked(),
            create_start_menu=self.cb_start.isChecked(),
            enable_autostart=self.cb_autostart.isChecked(),
            parent=self,
        )
        w.progress.connect(self._on_progress)
        w.finished_install.connect(self._on_install_done)
        self._worker = w
        w.start()

    def _start_uninstall(self) -> None:
        self.prog_title.setText(f"Удаляем {APP_NAME}…")
        self.stack.setCurrentIndex(1)
        target = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else _default_install_dir()
        w = _UninstallWorker(install_dir=target, parent=self)
        w.progress.connect(self._on_progress)
        w.finished_uninstall.connect(self._on_uninstall_done)
        self._worker = w
        w.start()

    def _on_progress(self, pct: int, text: str) -> None:
        self.prog_bar.setValue(pct)
        self.prog_status.setText(text)

    def _on_install_done(self, ok: bool, msg: str, exe_path: str) -> None:
        self._installed_exe = exe_path
        self.done_badge.setText("✓ Установлено" if ok else "✕ Ошибка")
        self.done_badge.setObjectName("TagOk" if ok else "BannerError")
        self.done_title.setText(msg)
        self.done_sub.setText(
            f"Папка установки: {Path(exe_path).parent}" if ok and exe_path else "Проверьте права доступа к папке."
        )
        self.launch_btn.setVisible(ok and bool(exe_path) and Path(exe_path).is_file())
        self.stack.setCurrentIndex(2)

    def _on_uninstall_done(self, ok: bool, msg: str) -> None:
        self.done_badge.setText("✓ Удалено" if ok else "✕ Ошибка")
        self.done_title.setText(msg)
        self.done_sub.setText("")
        self.launch_btn.setVisible(False)
        self.stack.setCurrentIndex(2)

    def _launch_and_close(self) -> None:
        if self._installed_exe and Path(self._installed_exe).is_file():
            subprocess.Popen([self._installed_exe], close_fds=True)
        self.close()


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    load_legato_fonts()
    install_qt_i18n_hooks()
    set_language("auto")
    app.setPalette(build_app_palette("dark", "mint"))
    app.setStyleSheet(get_app_stylesheet("dark", "mint"))
    set_icon_theme("dark", "mint")

    uninstall = "--uninstall" in sys.argv[1:]
    win = PrismInstallerWindow(uninstall_mode=uninstall)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
