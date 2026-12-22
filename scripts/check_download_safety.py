"""Deterministic checks for the local download guard. No cookies or external services."""

import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config
from app.download_safety import (BUSY, CHALLENGE, ISOLATION, RATE_LIMIT, download_slot,
                                  run_guarded, stop_reason)
from app.workers import MediaPreviewWorker, YouTubeDownloadWorker, build_yt_dlp_command


class DownloadSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(config, "get_settings_path", return_value=self.tmp / "prefs.json"))
        self.enterContext(patch.object(config, "get_default_workspace_root", return_value=str(self.tmp)))
        self.worker = YouTubeDownloadWorker("https://example.invalid/test", "video", "720p", 192, str(self.tmp))

    def test_profile_migration(self):
        old = config.AppSettings(yt_cookies_browser="chrome", yt_playlist_pause=1, yt_playlist_confirm=1000,
                                 workspace_root=str(self.tmp))
        config.save_settings(old)
        settings = config.load_settings()
        self.assertEqual((settings.yt_cookies_browser, settings.yt_playlist_pause, settings.yt_playlist_confirm),
                         ("none", 10, 20))
        settings.yt_cookies_browser = settings.yt_cookie_consent = "edge"
        config.save_settings(settings)
        self.assertEqual(config.load_settings().yt_cookies_browser, "edge")

    def test_exclusive_lock_and_release(self):
        with download_slot() as first:
            self.assertTrue(first)
            result = []
            self.worker.finished_download.connect(lambda *args: result.append(args))
            self.worker.run()
            self.assertEqual(result[-1][1], BUSY)
            check = subprocess.run(
                [sys.executable, "-c", "from app.download_safety import download_slot\n"
                 "with download_slot() as acquired: assert not acquired"],
                cwd=Path(__file__).resolve().parents[1], timeout=20, creationflags=config.get_subprocess_flags())
            self.assertEqual(check.returncode, 0)
        with download_slot() as next_slot:
            self.assertTrue(next_slot)

    def test_default_commands(self):
        def command(**options):
            return build_yt_dlp_command(Path("yt-dlp.exe"), None, self.worker.url, "video", "720p", 192,
                                        str(self.tmp), **options)
        cmd = command()
        self.assertTrue(set(ISOLATION).issubset(cmd))
        self.assertNotIn("--cookies", cmd)
        self.assertNotIn("--cookies-from-browser", cmd)
        for arg, value in (("--playlist-end", "1"), ("--concurrent-fragments", "1"), ("--retries", "0"),
                           ("--extractor-retries", "0"), ("--fragment-retries", "0")):
            self.assertEqual(cmd[cmd.index(arg) + 1], value)
        self.assertIn("--abort-on-error", cmd)
        self.assertNotIn("--sleep-interval", cmd)
        limited = command(download_playlist=True, playlist_limit=19, playlist_pause=1)
        self.assertEqual(limited[limited.index("--playlist-end") + 1], "19")
        self.assertEqual(limited[limited.index("--sleep-interval") + 1], "10")
        custom = command(download_playlist=True, playlist_pause=30)
        self.assertEqual(custom[custom.index("--sleep-interval") + 1], "30")
        self.assertIn("--cookies-from-browser", command(cookies_browser="firefox"))

    def test_preview_stops_without_browser_fallback(self):
        for diagnostic, expected in (("ERROR: HTTP Error 429: Too Many Requests", RATE_LIMIT),
                                     ("WARNING: Sign in to confirm you’re not a bot", CHALLENGE)):
            preview = MediaPreviewWorker(self.worker.url, cookies_browser="chrome")
            events = []
            preview.preview_ready.connect(lambda *args: events.append(args))
            with patch("app.workers.run_guarded", return_value=subprocess.CompletedProcess(
                    [], 1, "", diagnostic + "\nCould not copy Chrome cookie database")) as launch:
                preview.run()
                launch.assert_called_once()
                self.assertTrue(set(ISOLATION).issubset(launch.call_args.args[0]))
                self.assertEqual(events, [(False, {}, expected)])

    def test_stop_before_next_item(self):
        for diagnostic, expected in (("ERROR: HTTP Error 429", RATE_LIMIT),
                                     ("WARNING: CAPTCHA required", CHALLENGE)):
            worker = self.worker
            worker.download_playlist = True
            worker.cookies_browser = "chrome"
            process = Mock(returncode=1)
            process.stdout = io.StringIO("@@ITEM@@1|22|A\n" + diagnostic +
                                         "\n@@FILEPATH@@unwanted.mp4\n")
            result, files = [], []
            worker.finished_download.connect(lambda *args: result.append(args))
            worker.file_downloaded.connect(files.append)
            with patch("app.workers.subprocess.Popen", return_value=process) as start, \
                    patch("app.workers.kill_process_tree") as kill:
                worker.run()
                kill.assert_called_once_with(process)
                start.assert_called_once()
                self.assertEqual(files, [])
                self.assertEqual(result[-1], (False, expected, "", False))
        self.assertEqual(stop_reason("HTTP Error 403: Forbidden"), "")

    def test_guarded_process_stops_on_warning(self):
        run = run_guarded(
            [sys.executable, "-c", "import sys,time;print('WARNING: CAPTCHA',file=sys.stderr,flush=True);"
             "time.sleep(8);print('unexpected')"], timeout=12)
        self.assertNotIn("unexpected", run.stdout)
        self.assertEqual(stop_reason(run.stderr), CHALLENGE)


if __name__ == "__main__":
    unittest.main()
