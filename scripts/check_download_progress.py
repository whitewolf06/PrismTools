"""Local segmented download with the release yt-dlp CLI, no third-party requests."""

import functools
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import find_ffmpeg, get_subprocess_flags
from app.errors import translate_yt_dlp_error
from app.workers import MediaPreviewWorker, YouTubeDownloadWorker, detect_media_service, download_stage


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/limited":
            self.server.limited += 1
            self.send_error(429, "Too Many Requests")
            return
        if self.path.endswith(".ts"):
            time.sleep(0.35)
        super().do_GET()

    def log_message(self, *args):
        pass


def main():
    assert detect_media_service("https://music.yandex.ru/album/23/track/11")[2:] == (True, False)
    assert detect_media_service("https://music.yandex.ru/users/me/playlists/1")[3]
    assert detect_media_service("https://open.spotify.com/playlist/123")[0] == "spotify"
    assert "Яндекс Музыка" in translate_yt_dlp_error("[yandexmusic:track] Failed to parse JSON: <!DOCTYPE")
    assert "429" in translate_yt_dlp_error("HTTP Error 429")
    assert "403" in translate_yt_dlp_error("HTTP Error 403")
    assert download_stage("[rutube] foo: Downloading m3u8 information") == "Выбор потока…"
    assert download_stage("WARNING: Retrying (1/3)") == "Повторная попытка…"

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        subprocess.run([str(find_ffmpeg()), "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x180:rate=20", "-t", "7", "-c:v", "libx264",
                        "-threads", "2", "-g", "20", "-hls_time", "1", "-hls_list_size", "0",
                        "-f", "hls", "media.m3u8"], cwd=folder, check=True,
                       creationflags=get_subprocess_flags())
        with ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=folder)) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                worker = YouTubeDownloadWorker(
                    f"http://127.0.0.1:{server.server_port}/media.m3u8", "video", "720p", 192,
                    str(root / "out"))
                events, stages, log, results = [], [], [], []
                worker.progress_updated.connect(lambda *args: events.append(args))
                worker.status_changed.connect(stages.append)
                worker.log_line.connect(log.append)
                worker.finished_download.connect(lambda *args: results.append(args))
                with patch.dict(os.environ, {"NO_PROXY": "127.0.0.1"}):
                    worker.run()
                print(list(dict.fromkeys(stages)), [event for event in events if event[0] > 0][:6])
                assert results and results[-1][0] and Path(results[-1][2]).is_file(), (results, log[-10:])
                assert any(0 < p < 100 and "фрагмент" in d for p, _, d in events), events
                assert events[-1][0] == 100

                server.limited = 0
                url = f"http://127.0.0.1:{server.server_port}/limited"
                preview = MediaPreviewWorker(url)
                outcomes = []
                preview.preview_ready.connect(lambda ok, info, err: outcomes.append((ok, err)))
                with patch.dict(os.environ, {"NO_PROXY": "127.0.0.1"}):
                    preview.run()
                    assert server.limited == 1 and not outcomes[0][0] and "429" in outcomes[0][1], outcomes
                    limited = YouTubeDownloadWorker(url, "video", "720p", 192, str(root / "out"))
                    limited.finished_download.connect(lambda ok, msg, *_: outcomes.append((ok, msg)))
                    limited.run()
                    assert server.limited == 2 and not outcomes[1][0] and "429" in outcomes[1][1], outcomes
                print("HTTP 429: one request each for preview and download, no retries")
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
