"""Exercise real queue, timeline, handoff and export paths on isolated test media."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QScrollArea

from app import config
from app.hotkeys import GlobalHotkeyManager
from app.main_window import MainWindow
from app.styles import build_app_palette, load_legato_fonts
from app.tab_settings import SettingsPage


def wait_until(condition, label, timeout=20):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, label
        QTest.qWait(20)
    QTest.qWait(30)


def run_process(*args):
    return subprocess.run(args, capture_output=True, check=True, timeout=20,
                          creationflags=config.get_subprocess_flags()).stdout


def check_file(path, streams, duration, height=None):
    assert config.safe_is_file(path), path
    info = json.loads(run_process(config.find_ffprobe(), "-v", "error", "-of", "json",
                                  "-show_entries", "stream=codec_type,height:format=duration", str(path)))
    assert {s["codec_type"] for s in info["streams"]} == streams, info
    if height:
        assert next(s["height"] for s in info["streams"] if s["codec_type"] == "video") == height, info
    actual = float(info["format"]["duration"])
    assert abs(actual - duration) < .13, (actual, duration)
    print(path.name, sorted(streams), actual)


def exercise(window, args):
    def verify_result(tab, path):
        with patch("app.tool_controls.open_file_default", return_value=True) as start, \
                patch("app.tool_controls.open_in_explorer", return_value=True) as reveal:
            assert tab.results.isVisible(), path
            tab.results.open_btn.click()
            tab.results.reveal_btn.click()
            start.assert_called_once_with(str(path))
            reveal.assert_called_once_with(str(path), select_file=True)

    def render(name):
        QTest.qWait(50)
        scroll = window.stack.currentWidget().findChild(QScrollArea)
        if scroll:
            assert not scroll.horizontalScrollBar().maximum(), name
        if args.screenshots:
            args.screenshots.mkdir(parents=True, exist_ok=True)
            assert window.grab().save(str(args.screenshots / f"{name}-{args.language}-{args.theme}.png"))

    prefs = window.settings
    shots = window.screenshot_tab
    images = window.images_tab
    folder = Path(prefs.get_shots_dir())
    folder.mkdir(parents=True, exist_ok=True)
    window.show()
    with patch("app.main_window.QApplication") as gui:
        gui.screens.return_value = [object(), object()]
        window._update_monitor_count()
    for i, page in enumerate(("overview", "images", "yt", "mp3", "dev", "video", "settings", "trim")):
        window.navigate_to(page)
        QTest.qWait(40)
        assert window.grab().save(str(folder / f"Screenshot_2026-12-22_14-20-{i:02d}.png"))
    window.media_library.notify_changed()
    window.navigate_to("shots")
    shots.reload_library()
    for width, mode, cols in ((880, "large", 1), (880, "grid", 2), (1190, "grid", 3),
                              (1510, "grid", 4), (880, "grid", 2), (1096, "grid", 3)):
        window.resize(width, 762)
        shots.view_mode_seg.set_value(mode, emit=True)
        render(f"gallery-{cols}")
        assert shots._last_grid_cols == cols, (shots._last_grid_cols, cols)
        assert shots.grid_layout.count() == 8
        for i in range(8):
            assert shots.grid_layout.getItemPosition(i)[:2] == divmod(i, cols)
    print("Screenshot layouts passed")

    window.navigate_to("images")
    images.source.mode.set_value("library", emit=True)
    assert images.source.library.isVisible() and not images.drop_zone.isVisible()
    images.lib_layout.itemAt(0).widget().findChild(QPushButton).click()
    images.lib_layout.itemAt(1).widget().findChild(QPushButton).click()
    render("image-queue")
    assert len(images._files) == images.table.rowCount() == 2
    images.convert_btn.click()
    assert not images.convert_btn.isEnabled()
    wait_until(lambda: images._worker is None, "image conversion")
    assert not images._files and not images.table.rowCount(), images.status_lbl.text()
    assert not images.convert_btn.isEnabled() and len(list(Path(prefs.get_images_dir()).iterdir())) == 2
    assert all(item.category == "shots" for item in images._lib_items)
    images.source.mode.set_value("files", emit=True)
    render("image-done")
    assert images.results.files.count() == 2
    images.results.files.setCurrentIndex(0)
    verify_result(images, images.results.files.itemData(0))
    invalid = folder.parent / "broken.png"
    invalid.write_bytes(b"invalid test image")
    files = list(folder.glob("*.png"))
    images._add_files([str(files[0]), str(invalid), str(files[1])])
    images.convert_btn.click()
    wait_until(lambda: images._worker is None, "partial image conversion")
    assert images._files == [str(invalid)] and images.table.rowCount() == 1
    assert images.convert_btn.isEnabled()
    images.clear_btn.click()
    images._add_files([str(p) for p in files])
    images.convert_btn.click()
    images.cancel_btn.click()
    wait_until(lambda: images._worker is None, "cancelled image conversion")
    assert 0 < len(images._files) == images.table.rowCount() <= len(files)
    print("Image queue success, partial failure and cancellation passed")

    recordings = Path(prefs.get_recordings_dir())
    recordings.mkdir(parents=True, exist_ok=True)
    video = recordings / "Запись экрана.mp4"
    run_process(config.find_ffmpeg(), "-v", "error", "-loop", "1", "-framerate", "25",
                "-i", str(folder / "Screenshot_2026-12-22_14-20-00.png"),
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                "-t", "3", "-vf", "scale=1096:762", "-c:v", "libx264", "-threads", "2",
                "-pix_fmt", "yuv420p", "-c:a", "aac", str(video))
    original = video.read_bytes()
    # A custom video folder must be discoverable even without a session event.
    external = Path(prefs.get_workspace_root()) / "Custom videos"
    external.mkdir()
    prefs.video_output_mode, prefs.video_custom_dir = "custom", str(external)
    other = external / "Other.mp4"
    for tab in (window.trim_tab, window.video_trim_tab):
        tab.source.mode.set_value("library", emit=True)
        tab.lib_filter_ctrl.set_value("rec", emit=True)
        assert any(item.path == video for item in tab._lib_items)
    other.write_bytes(original)
    for tab in (window.trim_tab, window.video_trim_tab):
        tab.lib_refresh_btn.click()
        assert {item.path for item in tab._lib_items} == {video, other}
        tab.source.mode.set_value("files", emit=True)
    prefs.video_output_mode, prefs.video_custom_dir = "workspace", ""
    window.media_library.register_file("rec", str(video))
    print("Audio and video libraries passed")
    window.navigate_to("video")
    render("recordings")
    window._open_in_video_studio(str(video))
    compressor = window.video_tab
    wait_until(lambda: compressor._src_video_info.get("duration"), "probe")
    render("compression")
    for preset, height in (("balanced", 762), ("compact720", 720)):
        compressor.preset_combo.setCurrentIndex(compressor.preset_combo.findData(preset))
        compressor.run_compress_btn.click()
        wait_until(lambda: not compressor.is_compressing(), "video compression")
        check_file(Path(compressor._last_output_path), {"audio", "video"}, 3, height=height)
        verify_result(compressor, compressor._last_output_path)
    compressor.trim_video_btn.click()
    assert window._current_page == "video_trim"

    for tab, key in ((window.video_trim_tab, "video_trim"), (window.trim_tab, "trim")):
        if key == "trim":
            window._open_in_trimmer(str(video))
        wait_until(lambda: tab._duration_ms > 0 and tab.timeline._peaks, "timeline")
        if tab.video:
            wait_until(lambda: tab.video_preview.sink.videoFrame().isValid(), "initial video frame", 5)
            assert not tab._poll_timer.isActive()
        tab._set_selection(400, 1700)
        tab._audio_output.setMuted(True)
        tab._on_timeline_seek(650)
        tab.preview_clip_btn.click()
        wait_until(lambda: not tab._poll_timer.isActive() and tab._player.position() >= 1650, "preview")
        if tab.video:
            assert tab._player.hasVideo()
            assert tab.video_preview.sink.videoFrame().isValid()
        window.resize(880, 620)
        render(f"{key}-small")
        window.resize(1096, 762)
        render(f"{key}-selected")
        if tab.video:
            image = tab.video_preview.grab().toImage()
            colors = {image.pixel(x, y) for x in range(0, image.width(), 10)
                      for y in range(0, image.height(), 10)}
            assert len(colors) > 10, "Video preview is blank"
        tab.save_clip_btn.click()
        wait_until(lambda: not tab.is_busy(), "clip export")
        assert tab._last_saved_file, tab.status_label.text()
        verify_result(tab, tab._last_saved_file)
        render(f"{key}-done")
        check_file(Path(tab._last_saved_file), {"audio", "video"} if tab.video else {"audio"}, 1.3)
        if tab.video:
            tab.mute_cb.setChecked(True)
            tab.output_name_edit.setText("Без звука.mp4")
            tab.save_clip_btn.click()
            wait_until(lambda: not tab.is_busy(), "muted video")
            silent = Path(tab._last_saved_file)
            assert silent.name == "Без звука.mp4", silent
            check_file(silent, {"video"}, 1.3)
            tab.load_file(str(silent))
            wait_until(lambda: not tab._has_audio and tab._duration_ms > 0, "silent input")
            assert tab.save_clip_btn.isEnabled()

    window.navigate_to("mp3")
    mp3 = window.mp3_tab
    mp3._add_files([str(video)])
    mp3.convert_btn.click()
    wait_until(lambda: mp3._worker is None, "MP3 conversion")
    assert not mp3._files and not mp3.file_table.rowCount(), mp3.status_label.text()
    check_file(Path(mp3._last_result_file), {"audio"}, 3)
    verify_result(mp3, mp3._last_result_file)
    render("mp3-done")
    assert mp3.status_label.contentsMargins().left() >= 12
    mp3._add_files([str(video), str(other)])
    mp3.convert_btn.click()
    wait_until(lambda: mp3._worker is None, "MP3 batch")
    assert mp3.results.files.count() == 2 and mp3.trim_result_btn.isVisible()
    mp3.results.files.setCurrentIndex(0)
    first = mp3.results.files.currentData()
    assert first != mp3._last_result_file
    verify_result(mp3, first)
    render("mp3-batch")
    with patch.object(window.trim_tab, "load_file") as load:
        mp3.trim_result_btn.click()
        load.assert_called_once_with(first)
    youtube = window.youtube_tab
    youtube._last_downloaded_file = str(video)
    youtube._downloaded_signature = youtube._current_download_signature()
    window.navigate_to("yt")
    youtube._update_controls_state()
    with patch("app.tab_youtube.open_file_default") as opened, patch("app.tab_youtube.open_in_explorer") as shown:
        youtube.open_file_btn.click()
        youtube.reveal_btn.click()
        opened.assert_called_once_with(str(video))
        shown.assert_called_once_with(str(video), select_file=True)
    assert not youtube.cut_video_btn.isHidden() and not youtube.compress_result_btn.isHidden()
    youtube._last_downloaded_file = mp3._last_result_file
    youtube.update_result_actions()
    assert youtube.cut_video_btn.isHidden() and youtube.compress_result_btn.isHidden()
    assert not youtube.trim_result_btn.isHidden()
    assert video.read_bytes() == original
    print("Media tools passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", action="store_true")
    parser.add_argument("--theme", default="dark")
    parser.add_argument("--language", default="ru")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    app = QApplication([])
    app.setStyle("Fusion")
    load_legato_fonts()
    app.setPalette(build_app_palette(args.theme, "cyan"))
    real = config.get_settings_path()
    backup = real.read_bytes() if real.exists() else None
    try:
        with TemporaryDirectory() as tmp, \
                patch.object(config, "get_settings_path", return_value=Path(tmp) / "test.json"), \
                patch.object(GlobalHotkeyManager, "register_action", return_value=(True, "")), \
                patch.object(SettingsPage, "_check_yt_dlp_version_async"), \
                patch("app.tab_images.show_toast"), patch("app.tab_video.show_toast"), \
                patch("app.tab_trim.show_toast"), patch("app.tab_mp3.show_toast"):
            config.save_settings(config.AppSettings(workspace_configured=True, workspace_root=tmp,
                                 ui_language=args.language, ui_theme=args.theme, ui_accent="cyan",
                                 shot_tray_on_close=False, update_auto_check=False))
            window = MainWindow(enable_tray=False, prompt_workspace=False)
            try:
                exercise(window, args)
            finally:
                window._force_quit = True
                window.close()
                QTest.qWait(100)
    finally:
        if backup is not None and not real.exists():
            real.write_bytes(backup)
        assert (real.read_bytes() if real.exists() else None) == backup
