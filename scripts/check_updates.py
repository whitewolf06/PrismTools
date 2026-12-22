"""Offline regression suite for both PrismTools release clients."""

import io
import json
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import releases
from app.config import DEFAULT_UPDATE_REPO as REPO
from app.i18n import set_language, tr
from app.updater import UpdateCheckWorker
from app.releases import latest_release, release_page

TAG = "v2.4.5"
BASE = f"https://github.com/{REPO}/releases"
ZIP = "PrismTools-v2.4.5-win64.zip"
EXE = "PrismTools-Setup.exe"


def api(*names):
    return io.BytesIO(json.dumps({"tag_name": TAG, "assets": [
        {"name": name, "size": 42} for name in names
    ]}).encode())


def web(url=BASE + "/tag/" + TAG):
    reply = io.BytesIO()
    reply.geturl = lambda: url
    return reply


def error(status, msg="", **fields):
    return urllib.error.HTTPError("", status, "", fields, io.BytesIO(json.dumps({"message": msg}).encode()))


class Checks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "cache.json"
        self.now = 1800000000
        self.enterContext(patch.object(releases, "_cache_path", return_value=self.path))
        self.enterContext(patch.object(releases.time, "time", side_effect=lambda: self.now))
        self.net = Mock()

    def test_success_cache_and_manual_refresh(self):
        self.net.open.side_effect = [api(EXE, ZIP), api(ZIP), api(EXE)]
        release = latest_release(REPO, self.net)
        self.assertEqual(release["setup"]["size"], 42)
        self.assertEqual(release["portable"]["download_url"], f"{BASE}/download/{TAG}/{ZIP}")
        self.assertEqual(latest_release(REPO, self.net), release)
        self.now += 70
        self.assertEqual(latest_release(REPO, self.net, automatic=True), release)
        self.assertNotIn("setup", latest_release(REPO, self.net))
        self.now += 901
        self.assertIn("setup", latest_release(REPO, self.net, automatic=True))
        self.assertEqual(self.net.open.call_count, 3)

    def test_worker_does_not_use_source_or_unknown_executables(self):
        self.net.open.side_effect = [api("source.zip", "other.exe", "../" + EXE)]
        worker = UpdateCheckWorker(REPO)
        events = []
        worker.check_finished.connect(lambda *args: events.append(args))
        with patch("app.updater._build_opener", return_value=self.net):
            worker.run()
        self.assertEqual(events[0][1]["asset_url"], "")
        self.assertEqual(events[0][1]["html_url"], BASE + "/tag/" + TAG)

    def test_forbidden_is_not_necessarily_a_limit(self):
        self.net.open.side_effect = [error(403), OSError(), error(404), OSError()]
        with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
            latest_release(REPO, self.net)
        with self.assertRaisesRegex(RuntimeError, "Публичный релиз"):
            latest_release(REPO, self.net)
        self.assertEqual(release_page(REPO), BASE + "/latest")

    def test_cooldown_also_applies_to_online_setup(self):
        self.net.open.side_effect = [error(429, **{"Retry-After": "300"}), web(), web(), api(ZIP)]
        self.assertIn("setup", latest_release(REPO, self.net))
        self.now += 100
        self.assertIn("portable", latest_release(REPO, self.net, setup=True))
        self.assertEqual(self.net.open.call_args.args[0].full_url, BASE + "/latest")
        self.now += 201
        self.assertNotIn("setup", latest_release(REPO, self.net))
        self.assertIn("api.github.com", self.net.open.call_args.args[0].full_url)

    def test_reset_time_and_translation(self):
        self.net.open.side_effect = [
            error(403, **{"X-RateLimit-Remaining": "0", "x-ratelimit-reset": str(self.now + 300)}), OSError()
        ]
        with self.assertRaises(RuntimeError) as e:
            latest_release(REPO, self.net)
        self.assertIn(datetime.fromtimestamp(self.now + 300).strftime("%H:%M:%S"), str(e.exception))
        set_language("en")
        self.addCleanup(set_language, "ru")
        self.assertIn("Try again after", tr(str(e.exception)))

    def test_bad_network_and_malformed_json(self):
        for problem in (TimeoutError(), error(500), error(403), io.BytesIO(b"[]"), io.BytesIO(b"bad")):
            self.net.open.side_effect = [problem, web()]
            self.assertEqual(latest_release(REPO, self.net, setup=True)["portable"]["asset_name"], ZIP)

    def test_other_repo_and_redirect_validation(self):
        self.path.write_text("not json")
        self.net.open.side_effect = [api(EXE), error(403), web(), error(403), web("https://example.com/tag/v1.0.0")]
        latest_release(REPO, self.net)
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                latest_release("owner/fork", self.net)
        self.assertFalse(release_page("owner/.."))


if __name__ == "__main__":
    unittest.main()
