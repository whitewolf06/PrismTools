"""Offscreen integration test. Optional --screenshots path exports the real widgets."""

import argparse
import os
from pathlib import Path
import sys
import weakref
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QEnterEvent
from PySide6.QtWidgets import QApplication, QPushButton
from app import config
from app.main_window import MainWindow
from app.hotkeys import GlobalHotkeyManager
from app.screenshot_editor import ScreenshotEditorWindow
from app.styles import build_app_palette, load_legato_fonts
from app.tab_settings import SettingsPage


def check_dev_profile(work):
    with patch.object(config, "get_app_dir", return_value=work):
        with patch.object(config, "DEV_MODE", False):
            config.save_settings(config.AppSettings(disabled_modules=["dev"], ui_accent="cyan"))
            original = config.get_settings_path()
            before = original.read_bytes()
        with patch.object(config, "DEV_MODE", True):
            dev = config.load_settings()
            assert dev.ui_accent == "cyan" and not dev.disabled_modules and not dev.update_auto_check
            dev.disabled_modules = ["yt"]
            config.save_settings(dev)
            assert config.load_settings().disabled_modules == ["yt"]
            assert config.get_settings_path() != original and original.read_bytes() == before


def run(app, work, language, mode, export):
    def settle():
        for _ in range(5):
            app.processEvents()

    def render(widget, name):
        settle()
        px = widget.grab()
        assert not px.isNull()
        if export:
            export.mkdir(parents=True, exist_ok=True)
            assert px.save(str(export / f"{name}-{language}-{mode}.png"))

    prefs = config.AppSettings(ui_theme=mode, ui_accent="cyan", ui_language=language,
                               workspace_configured=True, workspace_root=str(work),
                               shot_tray_on_close=False, update_auto_check=False)
    config.save_settings(prefs)
    app.setPalette(build_app_palette(mode, "cyan"))
    window = MainWindow(enable_tray=False, prompt_workspace=False)
    window.show()
    settle()
    home = window.overview_page
    tray = window.tray_popover
    assert all(x is window or not x.isVisible() for x in app.topLevelWidgets())
    print("home", window.size().toTuple(), home.minimumSizeHint().toTuple(), flush=True)
    render(window, "empty")
    assert home.empty.isVisible()
    btn = home.folder_buttons["shots"]
    p = QPointF(5, 5)
    app.sendEvent(btn, QEnterEvent(p, p, p))
    assert not btn.effect.isEnabled()
    app.sendEvent(btn, QEvent(QEvent.Type.Leave))
    assert btn.effect.isEnabled()
    with patch("app.main_window.ensure_and_open_dir") as opened:
        for category, btn in home.folder_buttons.items():
            assert btn.isVisible()
            btn.click()
            opened.assert_called_with(window.settings.get_category_dir(category))
        assert opened.call_count == 6 and home.empty.isVisible()
        home.root_button.click()
        tray.folder_row.click()
        assert opened.call_count == 8 and home.empty.isVisible()
    with patch.object(window.screenshot_tab, "trigger_capture") as shot, \
            patch.object(window.video_tab, "trigger_record") as rec, \
            patch.object(window, "trigger_color_picker") as pick:
        for key, tile, handler in (("shots",home.shots,shot),("video",home.video,rec)):
            for m, button in (("area",tile.area),("full",tile.full)):
                button.click()
                handler.assert_called_with(m, from_ui=True)
        home.tools["pipette"].click()
        pick.assert_called_once_with(from_ui=True)
        tray.refresh_info("1920 × 1080", True, 17)
        tray.show()
        render(tray, "tray")
        for key, action in (("area",shot),("rec",rec),("full",shot),("picker",pick)):
            tray.show()
            calls = action.call_count
            tray.actions[key].click()
            assert not tray.isVisible() and action.call_count == calls+1
    assert abs(home.shots.width()-home.video.width())<=1
    hit = Mock()
    for sender, key, name, tool, meta in [
        (window.mp3_tab, "♫", "Interview.mp3", "Видео → MP3", "192 kbps"),
        (window.images_tab, "images", "4 × WebP", "Изображения", "1.2 MB"),
        (window.video_tab, "record", "Screen 2026-12-22.mp4", "Запись экрана", "54.3 MB"),
        (window.screenshot_tab, "✂", "Screenshot 1920 × 1080", "Скриншоты", "В буфере"),
    ]:
        sender.activity_logged.emit(key, name, tool, meta, hit)
    render(window, "home")
    assert home.activity_layout.count()==5
    home.activity_layout.itemAt(0).widget().click()
    hit.assert_called_once_with()
    window.resize(880,620)
    render(window,"small")
    print("small",window.size().toTuple(), "last sidebar row", home.root_button.geometry().getRect(),flush=True)
    window.resize(1096,762)
    for key in ["shots","video","images","yt","mp3","trim","dev","settings"]:
        if key == "settings":
            window.settings_btn.click()
        else:
            home.tools[key].click()
        assert window._current_page == key
        render(window,key)
        window.brand_mark.click()
        settle()
        assert window._current_page=="overview" and home.activity_layout.count()==5
    home.clear_act_btn.click()
    settle()
    assert home.empty.isVisible()
    window.dev_tab.open_subtool("gen")
    with patch("app.tab_dev.QApplication") as qt, patch.object(home, "add_activity", wraps=home.add_activity) as logged:
        window.dev_tab._copy_result("private-sample-data")
        qt.clipboard().setText.assert_called_once_with("private-sample-data")
        logged.assert_called_once()
        assert "private-sample-data" not in str(logged.call_args)
    home.activity_layout.itemAt(0).widget().click()
    assert window._current_page == "dev" and window.dev_tab.sub_nav.value() == "gen"
    window.brand_mark.click()
    home.clear_act_btn.click()
    settle()
    # Synthetic captures must not touch the system clipboard or keep evicted pixmaps alive.
    shots = window.screenshot_tab
    sample = home.grab().scaledToWidth(96)
    saved = work / "example.png"
    work.mkdir(parents=True, exist_ok=True)
    with patch("app.tab_screenshot.copy_pixmap_to_clipboard"), \
            patch.object(shots, "_show_toast_for_record", lambda *_: None), \
            patch.object(shots, "_render_library"), \
            patch.object(shots, "open_editor_for_record") as memory, \
            patch.object(shots, "open_editor_for_disk_file") as disk:
        window.settings.shot_after_capture = "toast"
        window.settings.shot_auto_save = False
        shots._on_captured(sample, app.primaryScreen())
        original = weakref.ref(shots._records[0])
        first = home.activity_layout.itemAt(0).widget()
        first.click()
        memory.assert_called_once()
        memory.reset_mock()
        assert sample.save(str(saved))
        shots._records[0].saved_path = str(saved)
        for _ in range(12):
            shots._on_captured(sample, app.primaryScreen())
        assert len(shots._records) == 12 and original() is None
        first.click()
        disk.assert_called_once_with(saved)
    home.clear_act_btn.click()
    settle()
    editor = ScreenshotEditorWindow(home.grab(), str(work), mode, "cyan", parent=window)
    editor.show()
    render(editor, "editor")
    assert all(not b.icon().isNull() for b in editor._tool_buttons.values())
    editor.close()
    home.key_box.findChild(QPushButton).click()
    settle()
    assert window._current_page == "settings" and window.settings_page.area_hk_combo.isVisible()
    window.brand_mark.click()
    window.settings.shot_hotkey_area = "f9"
    window.settings.shot_hotkey_full = "ctrl+printscreen"
    with patch.object(window.hotkeys, "register_action", return_value=(False, "Busy")):
        window._sync_global_hotkeys()
        for cap in (home.shots.key, home.key_rows["area"][1], tray.caps["area"]):
            assert "F9" in cap.text() and cap.objectName() == "KeyConflict"
        render(window, "conflict")
    window._sync_global_hotkeys()
    assert home.shots.key.objectName() == "Keycap"
    window._on_recording_state_changed(True)
    assert not home.video.full.isEnabled()
    window._on_recording_state_changed(False)
    assert home.video.full.isEnabled()
    for disabled in (["video", "dev", "images"], list(config.OPTIONAL_MODULE_KEYS), []):
        window.settings.disabled_modules = disabled
        window._apply_enabled_modules()
        settle()
        assert all(b.isVisible() == (key not in disabled) for key, b in home.tools.items())
        assert tray.actions["rec"].isHidden() == ("video" in disabled)
        assert home.folder_buttons["rec"].isVisible() == ("video" not in disabled)
        assert home.restore.isVisible() == (len(disabled) == 8)
        assert home.empty.isVisible()
    for accent in ("mint", "blue", "indigo", "cyan"):
        window.set_theme("light" if mode == "dark" else "dark", accent)
        settle()
        assert not window.grab().isNull()
    assert all(x is window or not x.isVisible() for x in app.topLevelWidgets())
    window._force_quit = True
    window.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--language", default="ru")
    parser.add_argument("--theme", default="dark")
    args = parser.parse_args()
    app = QApplication([])
    app.setStyle("Fusion")
    load_legato_fonts()
    real = config.get_settings_path()
    backup = real.read_bytes() if real.exists() else None
    try:
        with TemporaryDirectory() as temp, \
                patch.object(GlobalHotkeyManager,"register_action",return_value=(True,"")), \
                patch.object(SettingsPage,"_check_yt_dlp_version_async",return_value=None):
            check_dev_profile(Path(temp))
            with patch.object(config, "get_settings_path", return_value=Path(temp) / "prefs.json"):
                run(app, Path(temp) / "PrismTools", args.language, args.theme, args.screenshots)
            print("Passed", args.language, args.theme)
    finally:
        if backup is not None and not real.exists():
            real.write_bytes(backup)
        assert (real.read_bytes() if real.exists() else None) == backup
