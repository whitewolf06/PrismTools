"""Offscreen integration test. Optional --screenshots path exports the real widgets."""

import argparse
import os
import subprocess
import time
from pathlib import Path
import sys
import weakref
import json
import tomllib
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QScrollArea
from app import config
import main as desktop
from app.main_window import MainWindow
from app.mcp_dialog import McpDialog
from app.hotkeys import GlobalHotkeyManager
from app.screenshot_editor import ScreenshotEditorWindow
from app.screenshot_capture import ScreenshotToast
from app.color_picker import ColorPickedToast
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
    sidebar = window.sidebar
    tray = window.tray_popover
    assert all(x is window or not x.isVisible() for x in app.topLevelWidgets())
    assert not home.findChild(QLabel, "StartTitle")
    assert not sidebar.findChild(QLabel, "QuickSectionTitle")
    with patch("app.main_window.QApplication") as gui:
        for count in (1, 5, 2):
            gui.screens.return_value = [object()] * count
            window._update_monitor_count()
            assert window.monitors.text().startswith(f"{count} ")
    assert window.monitors.text() == ("2 monitors" if language == "en" else "2 монитора")
    assert window.monitors.parentWidget() == window.mini_btn.parentWidget()
    print("home", window.size().toTuple(), home.minimumSizeHint().toTuple(), flush=True)
    assert window.page_title_lbl.text() and sidebar.home_button.property("active")
    render(window, "empty")
    for key, info in sidebar.help_buttons.items():
        info.click()
        settle()
        popup = app.activePopupWidget()
        assert popup and popup.isVisible() and window._current_page == "overview", key
        if key == "video_trim":
            render(window, "help-window")
            render(popup, "help")
        QTest.keyClick(popup, Qt.Key.Key_Escape)
        settle()
        assert app.activePopupWidget() is None, key
    assert home.empty.isVisible()
    folder_icons = []
    for folder in home.folder_buttons.values():
        assert folder.image.graphicsEffect() is None
        icon = folder.image.pixmap().toImage()
        assert not icon.isNull() and icon not in folder_icons
        cover = icon.pixelColor(icon.width() // 2, icon.height() * 2 // 3)
        assert cover.red() > 220 and cover.green() > 165 and cover.blue() < 160
        folder_icons.append(icon)
    with patch("app.main_window.ensure_and_open_dir") as opened:
        for category, btn in home.folder_buttons.items():
            assert btn.isVisible()
            btn.click()
            opened.assert_called_with(window.settings.get_category_dir(category))
        assert opened.call_count == 6 and home.empty.isVisible()
        sidebar.root_button.click()
        tray.folder_row.click()
        assert opened.call_count == 8 and home.empty.isVisible()
        for category, folder in tray._folder_chips.items():
            folder.click()
            opened.assert_called_with(window.settings.get_category_dir(category))
        assert opened.call_count == 14 and home.empty.isVisible()
    with patch.object(window.screenshot_tab, "trigger_capture") as shot, \
            patch.object(window.video_tab, "trigger_record") as rec, \
            patch.object(window, "trigger_color_picker") as pick:
        for key, tile, handler in (("shots",home.shots,shot),("video",home.video,rec)):
            for m, button in (("area",tile.area),("full",tile.full)):
                button.click()
                handler.assert_called_with(m, from_ui=True)
        sidebar.tools["pipette"].click()
        pick.assert_called_once_with(from_ui=True)
        tray.refresh_info("Последний скрин (сохранён) · 1920×1080", True, 17)
        tray.show_near_tray()
        render(tray, "tray")
        print("tray", tray.size().toTuple())
        assert tray.card.layout().spacing() >= 8
        assert tray.shortcuts.layout().spacing() >= 5
        assert tray.quit_row.height() >= 32 and tray.open_app_btn.height() >= 52
        assert tray.quit_row.geometry().bottom() < tray.card.height()
        assert all(row.isVisible() for row in tray.key_rows.values())
        assert all(folder.isVisible() for folder in tray._folder_chips.values())
        assert all(folder.name_label.width() >= folder.name_label.sizeHint().width()
                   for folder in tray._folder_chips.values())
        assert "1920" in tray.status_lbl.text()
        tray.hide()
        with patch("app.tray_popover.QGuiApplication") as gui:
            for height in (640, 580, 800):
                gui.screenAt.return_value.availableGeometry.return_value = QRect(0, 0, 1024, height)
                tray.show_near_tray()
                settle()
                assert tray.height() <= height - 16, (height, tray.height())
                assert tray.quit_row.geometry().bottom() < tray.card.height()
                if height == 580:
                    render(tray, "tray-small")
                tray.hide()
            assert tray.card.layout().spacing() >= 8
        tray.refresh_info()
        assert not tray.edit_last_row.isEnabled()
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
    initial_sidebar = sidebar.geometry()
    assert set(sidebar.mcp_buttons) == {"yt", "trim", "video_trim", "mp3", "compress"}
    assert list(sidebar.tools)[:6] == ["shots", "video", "compress", "video_trim", "mp3", "trim"]
    assert home.mcp_btn.isVisible() and not prefs.mcp_enabled
    with patch.object(McpDialog, "exec", return_value=0) as opened:
        home.mcp_btn.click()
        for btn in sidebar.mcp_buttons.values():
            btn.click()
        assert opened.call_count == 6
    dlg = McpDialog(window.settings, "mp3", window)
    panel = dlg.panel
    dlg.show()
    assert set(panel.tools) == set(sidebar.mcp_buttons)
    for key in ("mp3", "compress"):
        panel.tools[key].click()
        assert key not in config.load_settings().mcp_tools
        panel.tools[key].click()
        assert key in config.load_settings().mcp_tools
    panel.enabled.click()
    assert config.load_settings().mcp_enabled
    with patch("app.mcp_dialog.save_settings", return_value=False):
        panel.enabled.click()
        assert panel.enabled.isChecked() and window.settings.mcp_enabled
        assert "MCP" in panel.state.text()
    panel.folders["shots"].click()
    assert "shots" not in config.load_settings().mcp_folders
    render(dlg, "mcp")
    panel.manual_btn.click()
    assert panel.manual.isVisible()
    toml = tomllib.loads(panel.code.toPlainText())["mcp_servers"]["prismtools"]
    panel.format.set_value("json", emit=True)
    entry = json.loads(panel.code.toPlainText())["mcpServers"]["prismtools"]
    assert all(toml[k] == v for k, v in entry.items())
    assert ("--dev" in entry["args"]) == config.DEV_MODE
    with patch("app.mcp_dialog.QApplication") as gui:
        panel.copy_btn.click()
        gui.clipboard().setText.assert_called_once_with(panel.code.toPlainText())
        gui.clipboard().setText.reset_mock()
        panel.prompt_btn.click()
        prompt = gui.clipboard().setText.call_args.args[0]
        assert "get_skill" in prompt and "list_folders" in prompt and json.dumps(entry["command"]) in prompt
    render(dlg, "mcp-json")
    dlg.close()
    sidebar.refresh_mcp()
    page = window.settings_page
    window.navigate_to("settings")
    page.focus_section("mcp")
    assert not page.findChildren(QLabel, "ThemeBadge")
    panel = page.mcp_panel
    panel.refresh()
    render(window, "settings-mcp")
    assert panel.isVisible() and panel.enabled.isChecked() and not panel.folders["shots"].isChecked()
    assert not page.scroll.horizontalScrollBar().maximum()
    panel.select_group(panel.tools, False)
    assert not config.load_settings().mcp_tools and not sidebar.mcp_buttons["mp3"].property("connected")
    panel.select_group(panel.tools, True)
    assert sidebar.mcp_buttons["mp3"].property("connected")
    panel.select_group(panel.folders, False)
    assert not config.load_settings().mcp_folders
    panel.select_group(panel.folders, True)
    assert set(config.load_settings().mcp_folders) == set(config.MCP_FOLDERS)
    with patch("app.mcp_setup.codex_config_path", return_value=work / "codex" / "config.toml"), \
            patch("app.mcp_setup.user_skill_dir", return_value=work / "skills" / "prismtools"):
        panel.connect_btn.click()
        assert (work / "codex" / "config.toml").is_file() and (work / "skills" / "prismtools" / "SKILL.md").is_file()
        panel.connect_btn.click()
        render(window, "codex-connected")
    window.resize(880, 620)
    render(window, "settings-mcp-small")
    assert not page.scroll.horizontalScrollBar().maximum()
    assert panel.manual_btn.geometry().right() < panel.manual_btn.parentWidget().width()
    window.resize(1096, 762)
    page.focus_section()
    window.navigate_to("overview")
    sidebar.refresh_mcp()
    render(window, "home-mcp")
    instance = "PrismTools-Test-" + work.parent.name
    with patch.object(desktop, "INSTANCE_KEY", instance), \
            patch.object(window.media_library, "register_file") as register, \
            patch.object(window, "_restore_from_tray") as restore:
        server = desktop._start_instance_server({"win": window})
        try:
            target = Path(window.settings.get_trim_dir()) / "Тест.mp3"
            extracted = Path(window.settings.get_mp3_dir()) / "Дорожка.mp3"
            gif = Path(window.settings.get_video_out_dir()) / "Анимация.gif"
            for artifact in (target, extracted, gif):
                artifact.parent.mkdir(parents=True, exist_ok=True)
                artifact.write_bytes(b"test")
            assert server.isListening(), server.errorString()
            sender = subprocess.Popen(
                [sys.executable, "-B", "-c",
                 "import sys; from PySide6.QtCore import QCoreApplication; from app import mcp_access; "
                 "app = QCoreApplication(sys.argv); mcp_access.INSTANCE_KEY = sys.argv[1]; "
                 "mcp_access.notify_library('trim', 'trim', sys.argv[2]); "
                 "mcp_access.notify_library('mp3', 'mp3', sys.argv[3]); "
                 "mcp_access.notify_library('rec', 'video', sys.argv[4])",
                 instance, target.name, extracted.name, gif.name],
                cwd=ROOT, creationflags=config.get_subprocess_flags())
            while sender.poll() is None:
                app.processEvents()
                time.sleep(.01)
            assert sender.returncode == 0
            settle()
            assert [(call.args[0], Path(call.args[1])) for call in register.call_args_list] == [
                ("trim", target.resolve()), ("mp3", extracted.resolve()), ("rec", gif.resolve())]
            restore.assert_not_called()
        finally:
            server.close()
    page = window.settings_page
    assert sidebar.update_panel.isVisible() and sidebar.update_btn.isEnabled()
    assert sidebar.update_panel.geometry().bottom() < sidebar.modules_btn.y()
    render(sidebar, "sidebar")
    initial_action = sidebar.update_btn.text()
    release = dict(has_update=True, latest_version="0.20.0", asset_name="PrismTools-Setup.exe",
                   asset_url="https://example.invalid/setup.exe", html_url="https://example.invalid/release")
    with patch("app.tab_settings.UpdateCheckWorker") as check, \
            patch("app.tab_settings.UpdateDownloadWorker") as download, \
            patch("app.tab_settings.show_toast"), patch("app.tab_settings.QDesktopServices.openUrl") as web:
        check.return_value.repo = window.settings.update_repo
        sidebar.update_btn.click()
        assert not sidebar.update_btn.isEnabled() and sidebar.update_btn.text() != initial_action
        check.return_value.start.assert_called_once()
        check.return_value.check_finished.connect.call_args.args[0](False, {}, "Offline")
        page._on_app_update_check_done()
        assert sidebar.update_btn.isEnabled() and sidebar.update_btn.text() == initial_action
        page.open_release_btn.click()
        web.assert_called_once()
        assert web.call_args.args[0].toString().endswith("/releases/latest")
        web.reset_mock()
        window.navigate_to("settings")
        page.focus_section("updates")
        settle()
        assert page.open_release_btn.isVisible()
        render(window, "update-failed")
        window.navigate_to("overview")
        sidebar.update_btn.click()
        check.return_value.check_finished.connect.call_args.args[0](True, release, "")
        assert not sidebar.update_btn.isEnabled()
        page._on_app_update_check_done()
        render(window, "update")
        for w, h in [(880, 620), (1096, 762)]:
            window.resize(w, h)
            render(window, f"update-{w}")
            assert sidebar.update_panel.isVisible() and sidebar.update_btn.isEnabled()
            assert sidebar.update_label.width() >= sidebar.update_label.sizeHint().width()
            assert sidebar.root_button.geometry().bottom() < sidebar.height()
            assert all(b.isVisible() and b.geometry().bottom() < sidebar.update_panel.y()
                       for b in sidebar.tools.values())
        sidebar.update_btn.click()
        page.install_app_upd_btn.click()
        download.assert_called_once()
        download.return_value.start.assert_called_once()
        page._on_app_update_dl_progress(36, "36%")
        assert "36%" in sidebar.update_btn.text() and not sidebar.update_btn.isEnabled()
        page._on_app_update_downloaded(False, "", "Test")
        page._on_app_update_dl_done()
        assert sidebar.update_btn.isEnabled()
        with patch("app.tab_settings.launch_downloaded_installer", return_value=True) as launch, \
                patch.object(page, "quit_for_update_requested") as quit_signal:
            sidebar.update_btn.click()
            download.return_value.download_finished.connect.call_args.args[0](True, "test-setup.exe", "")
            launch.assert_called_once_with("test-setup.exe")
            quit_signal.emit.assert_called_once()
            page._on_app_update_dl_done()
        page._on_app_update_checked(True, dict(release, asset_url=""), "", False)
        sidebar.update_btn.click()
        web.assert_called_once()
        page._on_app_update_checked(True, dict(release, has_update=False), "", False)
        assert sidebar.update_panel.isVisible() and sidebar.update_btn.text() == initial_action
        render(window, "update-current")
        window.settings.update_auto_check = True
        window._check_updates_silently()
        assert check.call_count == 2
        window.settings.update_auto_check = False
    window.navigate_to("yt")
    yt = window.youtube_tab
    yt.url_edit.setText("https://open.spotify.com/playlist/example")
    settle()
    assert not yt.download_btn.isEnabled() and yt.music_open.isVisible()
    yt.url_edit.setText("https://music.yandex.ru/album/1/track/2")
    settle()
    assert yt.music_notice.isVisible() and yt.mode_segmented.value() == "audio"
    render(window, "music-link")
    yt.url_edit.setText("https://rutube.ru/video/example/")
    assert yt.download_btn.isEnabled() and not yt.music_open.isVisible()
    yt._on_title_received("PrismTools test")
    yt._on_status_changed("Загрузка видеопотока...")
    yt._on_progress_updated(47, "3.1 МБ/с", "47.0 МБ из 100.0 МБ • фрагмент 47/100 • осталось 00:17")
    yt._started_at = time.monotonic() - 31
    yt._last_event = time.monotonic() - 11
    yt._refresh_elapsed()
    settle()
    render(window, "download-wait")
    assert "00:17" not in yt.detail_label.text()
    assert ("Нет новых" if language == "ru" else "No progress") in yt.banner_label.text()
    yt.url_edit.clear()
    from app.download_dialog import DownloadConfirmation
    from PySide6.QtWidgets import QDialog

    def reject_warning(dialog):
        assert dialog.cancel.isDefault()
        dialog.show()
        render(dialog, "cookies-warning")
        assert any(("block" if language == "en" else "заблокировать") in label.text()
                   for label in dialog.findChildren(QLabel))
        dialog.reject()
        return QDialog.DialogCode.Rejected

    yt._set_cookies_mode_quick("none")
    window.navigate_to("settings")
    page.focus_section("yt")
    settle()
    render(window, "download-safety")
    with patch.object(DownloadConfirmation, "exec", reject_warning):
        page.yt_cookies_combo.setCurrentIndex(page.yt_cookies_combo.findData("chrome"))
    assert page.yt_cookies_combo.currentData() == config.load_settings().yt_cookies_browser == "none"
    fake = work / "demo.txt"
    fake.write_text("# dummy", encoding="utf8")
    with patch("app.download_dialog.QFileDialog.getOpenFileName", return_value=(str(fake), "")), \
            patch.object(DownloadConfirmation, "exec", return_value=QDialog.DialogCode.Rejected) as declined:
        page.yt_cookies_combo.setCurrentIndex(page.yt_cookies_combo.findData("file"))
        assert page.yt_cookies_combo.currentData() == "none"
        yt._set_cookies_mode_quick("file")
        yt._set_cookies_mode_quick("edge")
        assert declined.call_count == 3 and config.load_settings().yt_cookies_browser == "none"
    with patch.object(DownloadConfirmation, "exec", return_value=QDialog.DialogCode.Accepted) as accepted:
        yt._set_cookies_mode_quick("firefox")
        accepted.assert_called_once()
    assert config.load_settings().yt_cookies_browser == "firefox"
    page._save_general_settings()
    assert config.load_settings().yt_cookies_browser == "firefox"
    yt._set_cookies_mode_quick("none")
    assert config.load_settings().yt_cookies_browser == "none"

    window.navigate_to("yt")
    yt.url_edit.setText("https://example.invalid/playlist")
    yt._preview_context = yt._preview_signature()
    yt._on_preview_ready(True, {"title": "Playlist", "is_playlist": True, "playlist_count": 19}, "")
    assert not yt.playlist_cb.isChecked()
    yt.playlist_cb.setChecked(True)
    with patch("app.tab_youtube.YouTubeDownloadWorker") as worker, \
            patch("app.tab_youtube.confirm_playlist", return_value=False) as confirm:
        for count in (20, 0, 100):
            yt._playlist_size = count
            yt._start_download()
            confirm.assert_called_with(yt, window.settings, count)
        worker.assert_not_called()
        yt._playlist_size = 19
        yt._start_download()
        assert confirm.call_count == 3 and worker.call_args.kwargs["playlist_limit"] == 19
        worker.return_value.start.assert_called_once()
        yt._on_download_thread_done()
    yt.url_edit.clear()
    assert not yt.playlist_cb.isChecked()
    window.navigate_to("shots")
    shots = window.screenshot_tab
    for kind in ("success", "normal", "warning", "error", "success"):
        shots._set_banner("Скопировано в буфер обмена ✓  Можно вставлять (Ctrl+V)", kind)
        settle()
        if kind != "normal":
            margins = shots.status_banner.contentsMargins()
            assert min(margins.left(), margins.right()) >= 12 and min(margins.top(), margins.bottom()) >= 8
        else:
            assert shots.status_banner.contentsMargins().left() == 0
    render(window, "clipboard")
    for card, name in ((ScreenshotToast(home.grab(), str(work), mode, "cyan"), "screenshot-toast"),
                       (ColorPickedToast(QColor("#7851EE"), "hsl", mode, "cyan"), "color-toast")):
        card.show_on_screen()
        render(card, name)
        card.close()
    shots._set_banner("")
    window.navigate_to("overview")
    settle()
    floating = [
        window.toasts.show_toast("Скопировано в буфер ✓", kind="success"),
        window.toasts.show_toast("MP3 готов", "Interview 2026 12 22 — Studio recording.mp3",
                                 kind="success", action_label="Открыть", on_action=Mock()),
        window.toasts.show_toast("Ошибка загрузки обновления", "Не удалось скачать обновление.", kind="error"),
    ]
    QTest.qWait(320)
    render(window, "notifications")
    for upper, lower in zip(floating, floating[1:]):
        assert upper.geometry().bottom() + 12 <= lower.y()
    for toast in floating:
        toast.dismiss()
    QTest.qWait(260)
    assert home.activity_layout.count()==5
    home.activity_layout.itemAt(0).widget().click()
    hit.assert_called_once_with()
    window.resize(880,620)
    render(window,"small")
    print("small",window.size().toTuple(), "last sidebar row", sidebar.root_button.geometry().getRect(),flush=True)
    def check_sidebar(key, expected):
        assert window.sidebar is sidebar and sidebar.isVisible()
        assert sidebar.geometry() == expected
        assert window.stack.geometry().right() < sidebar.x()
        assert sidebar.home_button.isVisible() and sidebar.home_button.accessibleName()
        for title in sidebar.findChildren(QLabel, "ToolTitle"):
            assert title.width() >= title.sizeHint().width(), title.text()
        assert window.monitors.isVisible() and window.monitors.geometry().right() < window.mini_btn.x()
        assert window.monitors.width() >= window.monitors.sizeHint().width()
        assert window.page_title_lbl.width() >= window.page_title_lbl.sizeHint().width(), key
        assert sidebar.root_button.isVisible()
        assert all(bool(b.property("active")) == (k == key) for k, b in sidebar.tools.items())
        assert all(b.isVisible() and b.geometry().bottom() < sidebar.root_button.y()
                   for b in sidebar.tools.values())
        scroll = window.stack.currentWidget().findChild(QScrollArea)
        if scroll:
            assert not scroll.horizontalScrollBar().maximum(), (window.width(), key)

    pages = ["shots", "video", "compress", "images", "yt", "mp3", "trim", "video_trim", "dev", "settings"]
    narrow = sidebar.geometry()
    for key in pages:
        (window.settings_btn if key == "settings" else sidebar.tools[key]).click()
        render(window, "small-" + key)
        check_sidebar(key, narrow)
    sidebar.home_button.click()
    settle()
    assert window._current_page == "overview"
    window.resize(1096,762)
    settle()
    normal = sidebar.geometry()
    assert normal == initial_sidebar, (normal, initial_sidebar)
    for key in pages:
        if key == "settings":
            window.settings_btn.click()
        else:
            sidebar.tools[key].click()
        assert window._current_page == key
        render(window,key)
        check_sidebar(key, normal)
        sidebar.home_button.click()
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
    canvas = editor.canvas
    buttons = editor._tool_buttons
    assert canvas._tool == "pen" and buttons["pen"].isChecked()
    render(buttons["pen"].parentWidget(), "editor-tools")
    icons = set()
    for btn in buttons.values():
        bitmap = btn.icon().pixmap(btn.iconSize()).toImage()
        pixels = tuple(bitmap.pixel(x, y) for x in range(bitmap.width()) for y in range(bitmap.height()))
        assert sum((px >> 24) > 64 for px in pixels) > 45 and pixels not in icons
        icons.add(pixels)
    editor._set_status("Скопировано в буфер обмена ✓  Можно вставлять (Ctrl+V)", "success")
    render(editor, "editor-copied")
    assert editor.status_lbl.contentsMargins().left() >= 12
    assert all(not b.icon().isNull() for b in editor._tool_buttons.values())
    editor.resize(780, 500)
    settle()
    editor._fit_canvas()
    render(editor, "editor-small")
    for digit, kind in enumerate(("arrow", "rect", "highlight", "pen", "text", "blur", "crop"), 1):
        btn = buttons[kind]
        assert btn.cap.isVisible() and btn.cap.text() == str(digit)
        assert btn.rect().contains(btn.cap.geometry())
        QTest.keyClick(editor, Qt.Key(Qt.Key.Key_0 + digit))
        assert canvas._tool == kind and [k for k, b in buttons.items() if b.isChecked()] == [kind]
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=QPoint(150, 120))
    render(editor, "editor-crop")
    assert editor.apply_crop_btn.isVisible()
    QTest.keyClick(editor, Qt.Key.Key_5)
    assert not canvas.has_pending_crop() and not editor.apply_crop_btn.isVisible()
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton)
    edit = canvas._text_input
    assert edit and edit.hasFocus()
    QTest.keyClicks(edit, "1234567")
    assert edit.text() == "1234567" and canvas._tool == "text"
    QTest.keyClick(edit, Qt.Key.Key_Return)
    assert canvas._items[-1].text == "1234567"
    QTest.keyClick(editor, Qt.Key.Key_2, Qt.KeyboardModifier.KeypadModifier)
    assert canvas._tool == "rect"
    buttons["pen"].click()
    assert canvas._tool == "pen" and buttons["pen"].isChecked()
    assert editor.width() == 780 and all(b.width() >= b.sizeHint().width() for b in buttons.values()), [
        (b.text(), b.width(), b.sizeHint().width()) for b in buttons.values()]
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
        tray.show()
        render(tray, "tray-conflict")
        tray.hide()
    window._sync_global_hotkeys()
    assert home.shots.key.objectName() == "Keycap"
    window._on_recording_state_changed(True)
    assert not home.video.full.isEnabled()
    window._on_recording_state_changed(False)
    assert home.video.full.isEnabled()
    sidebar.tools["video"].click()
    for disabled in (["video", "dev", "images"], ["yt"], list(config.OPTIONAL_MODULE_KEYS), []):
        window.settings.disabled_modules = disabled
        window._apply_enabled_modules()
        settle()
        assert all(b.isVisible() == (key not in disabled) for key, b in sidebar.tools.items())
        assert tray.actions["rec"].isHidden() == ("video" in disabled)
        assert tray.key_rows["rec"].isHidden() == ("video" in disabled)
        assert tray._folder_chips["rec"].isHidden() == ("video" in disabled)
        assert window._current_page == "overview"
        assert home.folder_buttons["rec"].isVisible() == ("video" not in disabled)
        assert sidebar.modules_btn.isVisible() and f"{len(sidebar.tools)-len(disabled)}/{len(sidebar.tools)}" in sidebar.modules_btn.text()
        assert all(line.isVisible() == any(k not in disabled for k in keys)
                   for keys, line in sidebar.group_lines.items())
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
    parser.add_argument("--dev", action="store_true", help="Render the source build with its DEV badge")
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
