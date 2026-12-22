"""Exercise actual PySide6 card and folder buttons on disposable Windows files."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from app import config
from app.hotkeys import GlobalHotkeyManager
from app.main_window import MainWindow
from app.screenshot_capture import ScreenshotToast
from app.tab_screenshot import _ClickableThumb
from app.tab_settings import SettingsPage


def card_controls(tab, index=0):
    card = tab.grid_layout.itemAt(index).widget()
    edit, remove = card.findChildren(QPushButton)
    copy, save = card.actions()
    return card.findChild(_ClickableThumb), edit, copy, save, remove


def check_folders(window, expected, startfile):
    page = window.settings_page
    window.navigate_to("settings")
    buttons = [b for b in page.findChildren(QPushButton) if b.text().strip() in ("Открыть", "Открыть папку")]
    ids = ("workspace", "shots", "rec", "video", "img", "yt", "mp3", "trim")
    assert len(buttons) == len(ids), [b.text() for b in buttons]

    def check(button, key):
        startfile.reset_mock()
        button.click()
        startfile.assert_called_once_with(str(expected[key].resolve()))

    for button, key in zip(buttons, ids):
        check(button, key)
    check(window.sidebar.root_button, "workspace")
    check(window.tray_popover.folder_row, "workspace")
    for key, button in window.overview_page.folder_buttons.items():
        check(button, key)
        check(window.tray_popover._folder_chips[key], key)
    for page_id, button, key in (
        ("shots", window.screenshot_tab.open_dir_btn, "shots"),
        ("video", window.video_tab.rec_open_dir_btn, "rec"),
        ("compress", window.video_tab.open_result_dir_btn, "video"),
        ("video_trim", window.video_trim_tab.open_folder_btn, "video"),
        ("images", window.images_tab.open_folder_btn, "img"),
        ("yt", window.youtube_tab.open_folder_btn, "yt"),
        ("mp3", window.mp3_tab.open_folder_btn, "mp3"),
        ("trim", window.trim_tab.open_folder_btn, "trim"),
    ):
        window.navigate_to(page_id)
        check(button, key)
    assert window.overview_page.activity_layout.count() == 1


def check_cards(window, sample, select_file, clipboard):
    window.navigate_to("shots")
    tab = window.screenshot_tab
    folder = Path(window.settings.get_shots_dir())
    first = folder / "Снимок 1, пример.jpg"
    second = folder / "Второй (2).png"
    assert sample.save(str(first))
    other = sample.scaledToWidth(91)
    assert other.save(str(second))
    os.utime(first, (1600000000, 1600000000))
    tab.reload_library()
    assert [i.path for i in tab._disk_items] == [second, first]
    for mode in ("grid", "list", "large"):
        tab._on_view_mode_changed(mode)
        for idx, path in enumerate((second, first)):
            thumb, edit, copy, reveal, remove = card_controls(tab, idx)
            for control in (edit, thumb):
                QTest.mouseClick(control, Qt.MouseButton.LeftButton)
                editor = tab._open_editors[-1]
                assert Path(editor._saved_path) == path
                select_file.reset_mock()
                editor.reveal_btn.click()
                select_file.assert_called_once_with(str(path.resolve()))
                editor.close()
            clipboard.reset_mock()
            copy.trigger()
            clipboard.assert_called_once()
            assert clipboard.call_args.args[0].size() == QPixmap(str(path)).size()
            select_file.reset_mock()
            reveal.trigger()
            select_file.assert_called_once_with(str(path.resolve()))
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as confirm:
                remove.click()
                assert path.name in confirm.call_args.args[2] and path.is_file()

        with patch.object(tab, "_show_toast_for_record", lambda *_: None):
            tab._on_captured(sample, QApplication.primaryScreen())
        _, edit, copy, save, _ = card_controls(tab)
        rec = tab._records[0]
        assert not rec.saved_path
        edit.click()
        assert not tab._open_editors[-1]._saved_path
        tab._open_editors[-1].close()
        clipboard.reset_mock()
        copy.trigger()
        clipboard.assert_called_once_with(rec.pixmap)
        save.trigger()
        saved = Path(rec.saved_path)
        assert saved.is_file() and saved.parent == folder
        _, _, _, reveal, remove = card_controls(tab)
        select_file.reset_mock()
        reveal.trigger()
        select_file.assert_called_once_with(str(saved.resolve()))
        remove.click()
        assert not tab._records and saved.is_file()
        # Only remove the disposable fixture we just created.
        saved.unlink()
        tab.reload_library()

    toast = ScreenshotToast(sample, str(folder), saved_path=str(second))
    select_file.reset_mock()
    toast.save_btn.click()
    select_file.assert_called_once_with(str(second.resolve()))
    stale = card_controls(tab)[3]
    second.rename(second.with_suffix(".moved"))
    select_file.reset_mock()
    stale.trigger()
    select_file.assert_not_called()
    assert tab.status_banner.objectName() == "BannerWarning"
    assert [item.path for item in tab._disk_items] == [first]
    # The tray must notice external changes even when the library is already loaded.
    newest = folder / "Новый файл.jpg"
    assert other.save(str(newest))
    window._refresh_tray_popover(force=True)
    window.tray_popover.edit_last_row.click()
    assert Path(tab._open_editors[-1]._saved_path) == newest
    tab._open_editors[-1].close()
    assert tab.status_banner.objectName() != "BannerWarning"


def run(work):
    root = work / "Мой проект"
    prefs = config.AppSettings(workspace_configured=True, workspace_root=str(root), ui_language="ru",
                               update_auto_check=False, shot_after_capture="toast", shot_auto_save=False,
                               shot_tray_on_close=False)
    config.save_settings(prefs)
    window = MainWindow(enable_tray=False, prompt_workspace=False)
    window.show()
    QApplication.processEvents()
    try:
        with patch.object(os, "startfile", create=True) as startfile, \
                patch.object(config, "_win_select_in_explorer", return_value=True) as select_file, \
                patch("app.tab_screenshot.copy_pixmap_to_clipboard") as clipboard, \
                patch("app.tab_screenshot.show_toast"):
            expected = {key: root / sub for key, sub in config.WORKSPACE_SUBDIRS.items()}
            expected.update(workspace=root, video=root / "Recordings")
            check_folders(window, expected, startfile)
            print("Workspace buttons passed")
            custom = work / "Отдельные папки"
            for key in ("shots", "rec", "video", "img", "yt", "mp3", "trim"):
                expected[key] = custom / key
                expected[key].mkdir(parents=True)
                name = "shot" if key == "shots" else key
                with patch("app.tab_settings.QFileDialog.getExistingDirectory", return_value=str(expected[key])):
                    getattr(window.settings_page, "_choose_" + name + "_dir")()
            check_folders(window, expected, startfile)
            print("Custom folder buttons passed")
            assert Path(window.settings.get_shots_dir()) == custom / "shots"
            sample = QPixmap(128, 72)
            sample.fill(Qt.GlobalColor.cyan)
            check_cards(window, sample, select_file, clipboard)
            startfile.reset_mock()
            select_file.reset_mock()
            assert not config.open_in_explorer(custom / "missing")
            assert not config.open_in_explorer(custom / "missing.jpg", select_file=True)
            startfile.assert_not_called()
            select_file.assert_not_called()
            print("Disk, session, editor, toast, tray and stale paths passed")
    finally:
        window._force_quit = True
        window.close()


if __name__ == "__main__":
    app = QApplication([])
    app.setStyle("Fusion")
    originals = {p: p.read_bytes() for p in (ROOT / "settings.json", ROOT / "settings.dev.json") if p.exists()}
    try:
        with TemporaryDirectory() as tmp, \
                patch.object(config, "get_settings_path", return_value=Path(tmp) / "test.json"), \
                patch.object(GlobalHotkeyManager, "register_action", return_value=(True, "")), \
                patch.object(SettingsPage, "_check_yt_dlp_version_async", return_value=None):
            run(Path(tmp))
    finally:
        for path, backup in originals.items():
            if not path.exists():
                path.write_bytes(backup)
            assert path.read_bytes() == backup
