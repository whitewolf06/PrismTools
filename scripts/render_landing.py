"""Export the bilingual landing page gallery from real widgets and isolated demo media."""

import shutil
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from check_media_tools import (
    QApplication, GlobalHotkeyManager, MainWindow, QTest, SettingsPage,
    build_app_palette, config, load_legato_fonts, run_process, wait_until,
)
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QLineEdit
from app.icons import get_pixmap
from app.screenshot_editor import AnnotationItem, ScreenshotEditorWindow
from app.tool_sidebar import TOOL_GROUPS

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "assets"


def gallery(app, language):
    en = language == "en"
    prefs = config.AppSettings(
        ui_language=language, ui_theme="dark", ui_accent="cyan",
        workspace_configured=True, workspace_root="PrismTools",
        shot_tray_on_close=False, update_auto_check=False, mcp_enabled=True,
        mcp_folders=["rec", "video", "mp3", "yt", "trim"],
    )
    config.save_settings(prefs)
    app.setPalette(build_app_palette("dark", "cyan"))
    win = MainWindow(enable_tray=False, prompt_workspace=False)
    win.resize(1160, 822)
    win.show()
    QTest.qWait(150)
    assert all(w is win or not w.isVisible() for w in app.topLevelWidgets())
    home = win.overview_page
    private_paths = [str(p).casefold() for p in (Path.home(), Path.cwd())]

    def capture(name, widget=win):
        QTest.qWait(90)
        for field in widget.findChildren(QLabel) + widget.findChildren(QLineEdit):
            if field.isVisible() and any(p in field.text().casefold() for p in private_paths):
                raise ValueError(f"Personal path in {name}")
        pixmap = widget.grab()
        if not pixmap.save(str(OUTPUT / f"screen-{name}-{language}.png")):
            raise RuntimeError(name)

    with patch("app.main_window.QApplication") as gui:
        gui.screens.return_value = [object()] * 2
        win._update_monitor_count()
    for source, icon, name, title, detail in [
        (win.mp3_tab, "mp3", "Interview.mp3", "Video → MP3" if en else "Видео → MP3", "192 kbps"),
        (win.images_tab, "images", "Cover.webp", "Images" if en else "Изображения", "1440 × 900"),
        (win.video_tab, "record", "Demo.mp4", "Screen recording" if en else "Запись экрана", "1920 × 1080"),
        (win.screenshot_tab, "shots", "Interface.png", "Screenshots" if en else "Скриншоты", "1280 × 720"),
    ]:
        source.activity_logged.emit(icon, name, title, detail, lambda: None)
    capture("overview")
    tray = win.tray_popover
    tray.refresh_info(("Last screenshot (saved)" if en else "Последний скрин (сохранён)") + " · 1280×720", True, 1)
    tray.show_near_tray()
    capture("tray", tray)
    tray.hide()

    win.navigate_to("settings")
    win.settings_page.focus_section("mcp")
    assert not win.settings_page.findChildren(QLabel, "ThemeBadge")
    capture("mcp")
    win.navigate_to("dev")
    dev = win.dev_tab
    dev.sub_nav.set_value("json", emit=True)
    dev.json_edit.setPlainText('{"project":"PrismTools","export":{"format":"mp4","width":1920,"height":1080,"audio":true},"tags":["demo","screen"]}')
    dev._process_json()
    capture("dev")
    dev.sub_nav.set_value("colors", emit=True)
    for color in ("#905BFF", "#FFE58A", "#42CFED", "#28DCB3"):
        dev.record_picked_color(QColor(color))
    capture("pipette")
    shots = Path(prefs.get_shots_dir())
    shots.mkdir(parents=True, exist_ok=True)
    palette = shots / "Palette.png"
    dev.grab().save(str(palette))
    win.navigate_to("overview")
    QTest.qWait(80)
    target = home.video.area
    start = QPointF(target.mapTo(home, target.rect().topLeft())) - QPointF(5, 5)
    end = start + QPointF(target.width() + 10, target.height() + 10)
    editor = ScreenshotEditorWindow(home.grab(), str(shots), "dark", "cyan", parent=win)
    editor.resize(1096, 780)
    editor.show()
    editor._tool_buttons["arrow"].click()
    editor.canvas._items.extend([
        AnnotationItem("rect", "#FFD361", 3, start, end),
        AnnotationItem("arrow", "#FFD361", 4, end + QPointF(86, 102), end + QPointF(2, 3)),
    ])
    capture("editor", editor)
    editor.hide()
    interface = shots / "Interface.png"
    home.grab().save(str(interface))

    recordings = Path(prefs.get_recordings_dir())
    recordings.mkdir(parents=True, exist_ok=True)
    video = recordings / "Demo.mp4"
    run_process(config.find_ffmpeg(), "-v", "error", "-loop", "1", "-framerate", "12",
                "-i", str(palette), "-f", "lavfi", "-i",
                "aevalsrc=sin(880*PI*t)*(0.5+0.3*sin(2*t)+0.16*sin(11*t))*sin(4.6*t):s=44100",
                "-t", "12", "-vf", "scale=960:640", "-c:v", "libx264", "-threads", "2",
                "-pix_fmt", "yuv420p", "-c:a", "aac", str(video))
    win.media_library.register_file("rec", str(video))
    win.navigate_to("video")
    capture("record")
    win._open_in_video_studio(str(video.resolve()))
    wait_until(lambda: win.video_tab._src_video_info.get("duration"), "video details")
    capture("video")
    win.video_tab.trim_video_btn.click()
    for tab, name in [(win.video_trim_tab, "video_cut"), (win.trim_tab, "trim")]:
        if not tab.video:
            win._open_in_trimmer(str(video.resolve()))
        wait_until(lambda: tab._duration_ms > 0 and tab.timeline._peaks, "waveform")
        if tab.video:
            wait_until(lambda: tab.video_preview.sink.videoFrame().isValid(), "preview")
        tab._set_selection(2500, 9000)
        tab._on_timeline_seek(3800)
        capture(name)
        tab._player.stop()
    win.navigate_to("mp3")
    win.mp3_tab._add_files([str(video.resolve())])
    capture("mp3")
    win.navigate_to("images")
    win.images_tab._add_files([str(p.resolve()) for p in (palette, interface)])
    capture("images")
    win.navigate_to("yt")
    capture("youtube")
    win._force_quit = True
    win.close()
    app.processEvents()


if __name__ == "__main__":
    app = QApplication([])
    app.setStyle("Fusion")
    load_legato_fonts()
    profiles = [config.get_app_dir() / name for name in ("settings.json", "settings.dev.json")]
    backups = {p: p.read_bytes() if p.exists() else None for p in profiles}
    try:
        for lang in ("ru", "en"):
            with TemporaryDirectory(ignore_cleanup_errors=True) as temp, chdir(temp), \
                    patch.object(config, "get_settings_path", return_value=Path(temp) / "prefs.json"), \
                    patch.object(GlobalHotkeyManager, "register_action", return_value=(True, "")), \
                    patch.object(SettingsPage, "_check_yt_dlp_version_async", return_value=None):
                gallery(app, lang)
                print("Rendered", lang, flush=True)
        for group in TOOL_GROUPS:
            for _, icon, *_ in group:
                get_pixmap(icon, 112).save(str(OUTPUT / "icons" / f"{icon}.png"))
        shutil.copyfile(ROOT / "assets/icons/brand.png", OUTPUT / "brand.png")
        shutil.copyfile(ROOT / "assets/icon.ico", OUTPUT / "favicon.ico")
    finally:
        for path, backup in backups.items():
            if backup is not None and not path.exists():
                path.write_bytes(backup)
            assert (path.read_bytes() if path.exists() else None) == backup
