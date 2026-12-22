"""Background QThread workers for FFmpeg conversion and yt-dlp operations."""

from __future__ import annotations

import array
import json
import os
import re
import subprocess
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

from .config import (
    find_ffmpeg,
    find_ffprobe,
    find_js_runtime,
    find_yt_dlp,
    get_subprocess_flags,
    kill_process_tree,
    make_unique_path,
    safe_is_file,
)
from .errors import is_browser_cookie_error, translate_ffmpeg_error, translate_yt_dlp_error
from .download_safety import BUSY, GUARDS, ISOLATION, download_slot, run_guarded, stop_reason


def format_bytes(num_bytes: float) -> str:
    """Format byte size in Russian units."""
    if num_bytes < 0:
        return ""
    units = ["Б", "КБ", "МБ", "ГБ", "ТБ"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            if unit in ("Б", "КБ"):
                return f"{value:.0f} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} ТБ"


def format_speed(bytes_per_sec: float) -> str:
    if bytes_per_sec <= 0:
        return ""
    return f"{format_bytes(bytes_per_sec)}/с"


def format_eta(seconds: float) -> str:
    if seconds < 0:
        return ""
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def probe_media_info(file_path: Path, ffprobe_path: Optional[Path]) -> tuple[Optional[float], bool]:
    """Return (duration_seconds, has_audio_stream) via ffprobe."""
    if not ffprobe_path or not ffprobe_path.is_file():
        return None, True

    duration: Optional[float] = None
    has_audio = True

    try:
        dur_proc = subprocess.run(
            [
                str(ffprobe_path),
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=get_subprocess_flags(),
            timeout=15,
            check=False,
        )
        raw_dur = dur_proc.stdout.strip()
        if raw_dur and raw_dur != "N/A":
            val = float(raw_dur)
            if val > 0:
                duration = val
    except Exception:
        pass

    try:
        aud_proc = subprocess.run(
            [
                str(ffprobe_path),
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "csv=p=0",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=get_subprocess_flags(),
            timeout=15,
            check=False,
        )
        if aud_proc.returncode == 0:
            has_audio = "audio" in aud_proc.stdout.lower()
    except Exception:
        pass

    return duration, has_audio


def parse_ffmpeg_time_to_seconds(time_str: str) -> Optional[float]:
    """Parse HH:MM:SS.ffffff into seconds."""
    match = re.match(r"^(\d+):(\d+):(\d+(?:\.\d+)?)$", time_str.strip())
    if not match:
        return None
    hours, minutes, secs = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(secs)


class AudioExtractWorker(QThread):
    """Extract MP3 audio from one or more local video files using FFmpeg."""

    file_started = Signal(int, str)  # row_index, filename
    file_progress = Signal(int, int)  # row_index, percent (0..100)
    file_finished = Signal(int, str, str, str)  # row_index, state ("done"|"error"|"cancelled"), message, output_path
    overall_progress = Signal(int, str)  # overall_percent (0..100), status_text
    log_line = Signal(str)
    batch_finished = Signal(int, int, bool, str, str)  # ok_count, err_count, cancelled, last_file, last_dir

    def __init__(
        self,
        files: list[str],
        bitrate: int,
        use_source_dir: bool,
        custom_dir: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.files = list(files)
        self.bitrate = bitrate
        self.use_source_dir = use_source_dir
        self.custom_dir = custom_dir
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._current_process: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            proc = self._current_process
        if proc is not None:
            kill_process_tree(proc)

    def _is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def run(self) -> None:
        ffmpeg_path = find_ffmpeg()
        ffprobe_path = find_ffprobe()

        if not ffmpeg_path:
            msg = "Не найден FFmpeg (bin/ffmpeg.exe). Проверьте наличие файлов в папке bin."
            self.log_line.emit(f"[ОШИБКА] {msg}")
            for idx in range(len(self.files)):
                self.file_finished.emit(idx, "error", "FFmpeg не найден", "")
            self.batch_finished.emit(0, len(self.files), False, "", "")
            return

        total = len(self.files)
        succeeded = 0
        failed = 0
        last_output_file = ""
        last_output_dir = ""

        for idx, file_str in enumerate(self.files):
            if self._is_cancelled():
                self.file_finished.emit(idx, "cancelled", "Отменено", "")
                continue

            src_path = Path(file_str)
            self.file_started.emit(idx, src_path.name)
            self.overall_progress.emit(
                int((idx / max(total, 1)) * 100),
                f"Файл {idx + 1} из {total}: {src_path.name}",
            )

            if not safe_is_file(src_path):
                failed += 1
                err_msg = "Файл не найден"
                self.log_line.emit(f"[ОШИБКА] {src_path}: файл не существует.")
                self.file_finished.emit(idx, "error", err_msg, "")
                continue

            duration, has_audio = probe_media_info(src_path, ffprobe_path)
            if not has_audio:
                failed += 1
                err_msg = "В файле нет аудиодорожки"
                self.log_line.emit(
                    f"[ОШИБКА] {src_path.name}: в видеофайле отсутствует аудиодорожка."
                )
                self.file_finished.emit(idx, "error", err_msg, "")
                continue

            out_dir = src_path.parent if self.use_source_dir else Path(self.custom_dir)
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except Exception as exc:
                failed += 1
                err_msg = "Не удалось создать папку сохранения"
                self.log_line.emit(f"[ОШИБКА] Папка {out_dir}: {exc}")
                self.file_finished.emit(idx, "error", err_msg, "")
                continue

            out_path = make_unique_path(out_dir / f"{src_path.stem}.mp3")
            cmd = [
                str(ffmpeg_path),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src_path),
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                f"{self.bitrate}k",
                "-id3v2_version",
                "3",
                "-progress",
                "pipe:1",
                "-nostats",
                str(out_path),
            ]
            self.log_line.emit(f"$ {' '.join(cmd)}")

            stderr_lines: list[str] = []
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=get_subprocess_flags(),
                    bufsize=1,
                )
            except Exception as exc:
                failed += 1
                self.log_line.emit(f"[ОШИБКА] Не удалось запустить FFmpeg: {exc}")
                self.file_finished.emit(idx, "error", "Ошибка запуска FFmpeg", "")
                continue

            with self._lock:
                self._current_process = proc

            def _read_stderr(pipe) -> None:
                try:
                    for line in pipe:
                        cleaned = line.rstrip()
                        if cleaned:
                            stderr_lines.append(cleaned)
                except Exception:
                    pass

            err_thread = threading.Thread(target=_read_stderr, args=(proc.stderr,), daemon=True)
            err_thread.start()

            last_pct = -1
            if proc.stdout is not None:
                for raw_line in proc.stdout:
                    if self._is_cancelled():
                        kill_process_tree(proc)
                        break
                    line = raw_line.strip()
                    if not line or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    if duration and duration > 0:
                        current_sec: Optional[float] = None
                        if key == "out_time_us":
                            try:
                                us = int(val)
                                if us >= 0:
                                    current_sec = us / 1_000_000.0
                            except ValueError:
                                pass
                        elif key == "out_time" and val != "N/A":
                            current_sec = parse_ffmpeg_time_to_seconds(val)

                        if current_sec is not None:
                            pct = max(0, min(99, int((current_sec / duration) * 100)))
                            if pct != last_pct:
                                last_pct = pct
                                self.file_progress.emit(idx, pct)
                                total_pct = int(((idx + pct / 100.0) / max(total, 1)) * 100)
                                self.overall_progress.emit(
                                    total_pct,
                                    f"Файл {idx + 1} из {total}: {src_path.name} — {pct}%",
                                )

            proc.wait()
            err_thread.join(timeout=2)

            with self._lock:
                self._current_process = None

            if self._is_cancelled():
                self._remove_partial(out_path)
                self.log_line.emit(f"[ОТМЕНА] Конвертация прервана: {src_path.name}")
                self.file_finished.emit(idx, "cancelled", "Отменено", "")
                continue

            if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
                succeeded += 1
                last_output_file = str(out_path)
                last_output_dir = str(out_path.parent)
                self.file_progress.emit(idx, 100)
                self.log_line.emit(f"[ГОТОВО] {out_path}")
                self.file_finished.emit(idx, "done", "Готово", str(out_path))
            else:
                failed += 1
                self._remove_partial(out_path)
                raw_err = "\n".join(stderr_lines)
                if raw_err:
                    for eline in stderr_lines:
                        self.log_line.emit(f"[FFmpeg] {eline}")
                human_err = translate_ffmpeg_error(raw_err, proc.returncode or 1)
                self.file_finished.emit(idx, "error", human_err, "")

            self.overall_progress.emit(
                int(((idx + 1) / max(total, 1)) * 100),
                f"Обработано {idx + 1} из {total}",
            )

        self.batch_finished.emit(
            succeeded,
            failed,
            self._is_cancelled(),
            last_output_file,
            last_output_dir,
        )

    @staticmethod
    def _remove_partial(path: Path) -> None:
        try:
            if path.is_file():
                path.unlink()
        except Exception:
            pass


def detect_media_service(url: str) -> tuple[str, str, bool, bool]:
    """Detect platform from URL.

    Returns (service_id, display_name, is_audio_first, looks_like_playlist).
    """
    raw = url.strip()
    if not raw:
        return ("", "", False, False)
    if not raw.startswith(("http://", "https://")):
        return ("unknown", "Введите ссылку (https://...)", False, False)

    try:
        parsed = urllib.parse.urlparse(raw)
    except Exception:
        return ("generic", "Сайт (yt-dlp)", False, False)

    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (parsed.path or "").lower()
    query = urllib.parse.parse_qs(parsed.query or "")

    if host == "music.youtube.com":
        is_pl = "list" in query or "/playlist" in path
        return ("yt_music", "YouTube Music", True, is_pl)
    if host in ("youtube.com", "m.youtube.com", "youtu.be"):
        is_pl = "list" in query or "/playlist" in path
        return ("youtube", "YouTube", False, is_pl)
    if host in ("vk.com", "m.vk.com", "vkvideo.ru", "vk.ru"):
        is_pl = "playlist" in path or "audios" in path
        is_audio = "audio" in path and "video" not in path
        return ("vk", "VK Музыка" if is_audio else "VK Видео / VK", is_audio, is_pl)
    if host in ("music.yandex.ru", "music.yandex.com", "music.yandex.kz", "music.yandex.by", "music.yandex.ua"):
        return ("yandex_music", "Яндекс Музыка", True, "/playlists/" in path or "/playlist/" in path)
    if host in ("open.spotify.com", "play.spotify.com", "spotify.link", "spotify.com"):
        return ("spotify", "Spotify", True, "/playlist/" in path)
    if host.endswith("rutube.ru"):
        return ("rutube", "Rutube", False, "/plst/" in path)
    if host.endswith("soundcloud.com"):
        return ("soundcloud", "SoundCloud", True, "/sets/" in path)
    if host.endswith("twitch.tv"):
        return ("twitch", "Twitch", False, False)
    if host.endswith("bandcamp.com"):
        return ("bandcamp", "Bandcamp", True, "/album/" in path)
    if host.endswith("tiktok.com"):
        return ("tiktok", "TikTok", False, False)
    if host.endswith("vimeo.com"):
        return ("vimeo", "Vimeo", False, "/album/" in path or "/showcase/" in path)
    if host.endswith("dzen.ru"):
        return ("dzen", "Дзен", False, False)
    if host:
        return ("generic", f"{host} (yt-dlp)", False, "playlist" in path or "list" in query)
    return ("generic", "Сайт (yt-dlp)", False, False)


def _append_cookie_args(cmd: list[str], cookies_browser: str, cookies_file: str = "") -> None:
    """Append either --cookies <file> or --cookies-from-browser <browser> to yt-dlp command."""
    cf = (cookies_file or "").strip()
    if cookies_browser == "file":
        if cf and safe_is_file(cf):
            cmd.extend(["--cookies", cf])
    elif cookies_browser in ("chrome", "edge", "firefox"):
        cmd.extend(["--cookies-from-browser", cookies_browser])


class MediaPreviewWorker(QThread):
    """Fetch video/audio/playlist metadata and optional thumbnail via yt-dlp without downloading."""

    preview_ready = Signal(bool, dict, str)  # ok, info_dict, error_message

    def __init__(
        self,
        url: str,
        proxy: str = "",
        cookies_browser: str = "none",
        cookies_file: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.url = url.strip()
        self.proxy = proxy.strip()
        self.cookies_browser = cookies_browser
        self.cookies_file = (cookies_file or "").strip()
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            p = self._proc
        if p is not None:
            kill_process_tree(p)

    def _run_probe(
        self, yt_dlp_path: Path, cookies_browser: str, cookies_file: str
    ) -> tuple[int, str, str, Optional[str]]:
        cmd = [
            str(yt_dlp_path), *GUARDS,
            "--dump-single-json",
            "--flat-playlist",
            "--skip-download",
            "--encoding",
            "utf-8",
            "--playlist-end",
            "50",
        ]
        js_rt = find_js_runtime()
        if js_rt:
            cmd.extend(["--js-runtimes", f"{js_rt[0]}:{js_rt[1]}"])
        if self.proxy:
            cmd.extend(["--proxy", self.proxy])
        _append_cookie_args(cmd, cookies_browser, cookies_file)
        cmd.append(self.url)

        def started(proc):
            with self._lock:
                self._proc = proc
            if self._cancel_event.is_set():
                kill_process_tree(proc)

        try:
            result = run_guarded(cmd, timeout=30, on_start=started)
            reason = stop_reason(result.stderr)
            return result.returncode, result.stdout, result.stderr, reason or None
        except subprocess.TimeoutExpired:
            return -1, "", "", "Таймаут получения данных по ссылке."
        except Exception as exc:
            return -1, "", "", f"Ошибка запуска yt-dlp: {exc}"
        finally:
            with self._lock:
                self._proc = None

    def run(self) -> None:
        with download_slot() as acquired:
            if not acquired:
                self.preview_ready.emit(False, {}, BUSY)
                return
            self._preview()

    def _preview(self) -> None:
        yt_dlp_path = find_yt_dlp()
        if not yt_dlp_path:
            self.preview_ready.emit(False, {}, "Не найден bin/yt-dlp.exe.")
            return

        ret, stdout, stderr, fatal_err = self._run_probe(
            yt_dlp_path, self.cookies_browser, self.cookies_file
        )
        if fatal_err:
            self.preview_ready.emit(False, {}, fatal_err)
            return
        if self._cancel_event.is_set():
            return

        cookie_fallback = ""
        if (
            (ret != 0 or not stdout.strip())
            and self.cookies_browser in ("chrome", "edge", "firefox")
            and is_browser_cookie_error(stderr)
        ):
            # Chrome/Edge on Windows locks its cookie DB while open -> retry automatically without browser cookies
            cookie_fallback = self.cookies_browser
            ret2, stdout2, stderr2, fatal_err2 = self._run_probe(yt_dlp_path, "none", "")
            if self._cancel_event.is_set():
                return
            if not fatal_err2 and ret2 == 0 and stdout2.strip():
                ret, stdout, stderr = ret2, stdout2, stderr2
            else:
                if fatal_err2:
                    self.preview_ready.emit(False, {}, fatal_err2)
                    return
                err2 = translate_yt_dlp_error(stderr2 or stderr, ret2 or 1)
                self.preview_ready.emit(
                    False,
                    {},
                    f"Браузер ({cookie_fallback.title()}) заблокировал cookies, а без них: {err2}",
                )
                return

        if ret != 0 or not stdout.strip():
            err = translate_yt_dlp_error(stderr or "", ret or 1)
            self.preview_ready.emit(False, {}, err)
            return

        try:
            data = json.loads(stdout.strip().splitlines()[-1])
        except Exception:
            self.preview_ready.emit(False, {}, "Не удалось разобрать ответ сервиса.")
            return

        is_playlist = data.get("_type") == "playlist" or isinstance(data.get("entries"), list)
        entries = data.get("entries") if isinstance(data.get("entries"), list) else []
        count = data.get("playlist_count")
        playlist_count = count if type(count) is int and count > 0 else 0
        # A capped preview only establishes a lower bound, never a small playlist.
        playlist_count = max(playlist_count, len(entries)) if playlist_count else 0
        title = str(data.get("title") or "").strip()
        uploader = str(data.get("uploader") or data.get("channel") or data.get("creator") or "").strip()
        duration = data.get("duration")
        thumb_url = str(data.get("thumbnail") or "").strip()
        if not thumb_url and isinstance(data.get("thumbnails"), list) and data["thumbnails"]:
            thumb_url = str(data["thumbnails"][-1].get("url") or "").strip()
        if not thumb_url and entries:
            first = entries[0] or {}
            thumb_url = str(first.get("thumbnail") or "").strip()
            if not thumb_url and isinstance(first.get("thumbnails"), list) and first["thumbnails"]:
                thumb_url = str(first["thumbnails"][-1].get("url") or "").strip()

        thumb_bytes = b""
        if thumb_url and thumb_url.startswith(("http://", "https://")) and not self._cancel_event.is_set():
            try:
                handlers = []
                if self.proxy and self.proxy.startswith(("http://", "https://")):
                    handlers.append(urllib.request.ProxyHandler({"http": self.proxy, "https": self.proxy}))
                opener = urllib.request.build_opener(*handlers)
                req = urllib.request.Request(thumb_url, headers={"User-Agent": "Mozilla/5.0"})
                with opener.open(req, timeout=6) as resp:
                    thumb_bytes = resp.read(2 * 1024 * 1024)
            except Exception:
                thumb_bytes = b""

        if self._cancel_event.is_set():
            return

        info = {
            "title": title or "Без названия",
            "uploader": uploader,
            "duration": float(duration) if isinstance(duration, (int, float)) and duration > 0 else 0.0,
            "extractor": str(data.get("extractor_key") or data.get("extractor") or "").strip(),
            "is_playlist": is_playlist,
            "playlist_count": playlist_count,
            "thumb_bytes": thumb_bytes,
            "cookie_fallback": cookie_fallback,
        }
        self.preview_ready.emit(True, info, "")


def build_yt_dlp_command(
    yt_dlp_path: Path,
    ffmpeg_path: Optional[Path],
    url: str,
    mode: str,
    quality: str,
    bitrate: int,
    output_dir: str,
    proxy: str = "",
    cookies_browser: str = "none",
    cookies_file: str = "",
    download_playlist: bool = False,
    playlist_pause: int = 10,
    playlist_limit: int | None = None,
) -> list[str]:
    """Build a reliable multi-service yt-dlp CLI command for video (MP4) or audio (MP3) download."""
    cmd = [
        str(yt_dlp_path), *GUARDS,
        "--newline",
        "--no-color",
        "--encoding",
        "utf-8",
        "--yes-playlist" if download_playlist else "--no-playlist",
        "--windows-filenames",
        "--no-simulate",
        # --print implies quiet and otherwise suppresses progress, including templates.
        "--no-quiet",
        "--progress",
        "--progress-delta", "0.4",
        "--print",
        "before_dl:@@ITEM@@%(playlist_index)s|%(playlist_count)s|%(title)s",
        "--print",
        "after_move:@@FILEPATH@@%(filepath)s",
        "--progress-template",
        (
            "download:@@PROG@@%(progress.downloaded_bytes)s|"
            "%(progress.total_bytes)s|%(progress.total_bytes_estimate)s|"
            "%(progress.speed)s|%(progress.eta)s|%(progress._percent_str)s|"
            "%(progress.fragment_index)s|%(progress.fragment_count)s|%(info.vcodec)s"
        ),
        "--progress-template",
        "postprocess:@@POST@@%(progress.postprocessor)s|%(progress.status)s",
    ]

    if ffmpeg_path:
        cmd.extend(["--ffmpeg-location", str(ffmpeg_path.parent)])

    js_rt = find_js_runtime()
    if js_rt:
        rt_name, rt_path = js_rt
        cmd.extend(["--js-runtimes", f"{rt_name}:{rt_path}"])

    if download_playlist:
        cmd.extend(["--sleep-interval", str(max(10, playlist_pause))])
        if playlist_limit is not None:
            cmd.extend(["--playlist-end", str(max(1, playlist_limit))])
        out_template = str(
            Path(output_dir) / "%(playlist_title,Playlist).80s" / "%(playlist_index)02d - %(title).130s.%(ext)s"
        )
    else:
        # --no-playlist by itself does not limit a playlist-only URL.
        cmd.extend(["--playlist-end", "1"])
        out_template = str(Path(output_dir) / "%(title).160s.%(ext)s")
    cmd.extend(["-o", out_template])

    if mode == "audio":
        cmd.extend(
            [
                "-f",
                "bestaudio/best",
                "-x",
                "--audio-format",
                "mp3",
                "--audio-quality",
                f"{bitrate}K",
            ]
        )
    else:
        quality_formats = {
            "Лучшее": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
            "1080p": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
            "720p": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/bv*[height<=720]+ba/b[height<=720]/b",
            "480p": "bv*[height<=480][ext=mp4]+ba[ext=m4a]/bv*[height<=480]+ba/b[height<=480]/b",
        }
        fmt = quality_formats.get(quality, quality_formats["Лучшее"])
        cmd.extend(["-f", fmt, "--merge-output-format", "mp4"])

    clean_proxy = proxy.strip()
    if clean_proxy:
        cmd.extend(["--proxy", clean_proxy])

    _append_cookie_args(cmd, cookies_browser, cookies_file)

    cmd.append(url.strip())
    return cmd


def _parse_float(value: str) -> Optional[float]:
    v = value.strip()
    if not v or v.upper() in ("NA", "NONE", "N/A"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def download_stage(line: str) -> str:
    """Map only real extractor events to phases, without simulating progress."""
    lower = line.lower()
    if "retrying" in lower:
        return "Повторная попытка…"
    if not lower.startswith("["):
        return ""
    if "extracting url:" in lower:
        return "Проверка ссылки…"
    if "downloading playlist:" in lower or "downloading item " in lower:
        return "Чтение плейлиста…"
    if "downloading" in lower:
        if any(token in lower for token in ("m3u8", "mpd manifest", "dash manifest", "formats")):
            return "Выбор потока…"
        if "webpage" in lower:
            return "Загрузка страницы…"
        if any(token in lower for token in ("json", "metadata", "options", "api", "information")):
            return "Получение данных…"
    if "total fragments:" in lower or "downloading 1 format" in lower:
        return "Подготовка загрузки…"
    return ""


class YouTubeDownloadWorker(QThread):
    """Download video (MP4), audio (MP3), or playlists from YouTube, VK, Rutube, SoundCloud, etc. via yt-dlp."""

    title_received = Signal(str)
    status_changed = Signal(str)
    progress_updated = Signal(int, str, str)  # percent (-1 = indeterminate), speed_str, detail_str
    file_downloaded = Signal(str)  # emitted per completed item (useful for playlists)
    log_line = Signal(str)
    finished_download = Signal(bool, str, str, bool)  # success, message, last_file_path, cancelled

    def __init__(
        self,
        url: str,
        mode: str,
        quality: str,
        bitrate: int,
        output_dir: str,
        proxy: str = "",
        cookies_browser: str = "none",
        cookies_file: str = "",
        download_playlist: bool = False,
        parent=None,
        *,
        playlist_pause: int = 10,
        playlist_limit: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.url = url.strip()
        self.mode = mode
        self.quality = quality
        self.bitrate = bitrate
        self.output_dir = output_dir
        self.proxy = proxy.strip()
        self.cookies_browser = cookies_browser
        self.cookies_file = (cookies_file or "").strip()
        self.download_playlist = download_playlist
        self.playlist_pause = playlist_pause
        self.playlist_limit = playlist_limit
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._process: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            proc = self._process
        if proc is not None:
            kill_process_tree(proc)

    def _is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def _run_attempt(
        self,
        yt_dlp_path: Path,
        ffmpeg_path: Path,
        cookies_browser: str,
        cookies_file: str,
    ) -> tuple[int, list[str], str, str, list[str], Optional[str]]:
        cmd = build_yt_dlp_command(
            yt_dlp_path=yt_dlp_path,
            ffmpeg_path=ffmpeg_path,
            url=self.url,
            mode=self.mode,
            quality=self.quality,
            bitrate=self.bitrate,
            output_dir=self.output_dir,
            proxy=self.proxy,
            cookies_browser=cookies_browser,
            cookies_file=cookies_file,
            download_playlist=self.download_playlist,
            playlist_pause=self.playlist_pause,
            playlist_limit=self.playlist_limit,
        )

        # The full command may contain proxy credentials and signed links.
        self.log_line.emit(f"yt-dlp · {detect_media_service(self.url)[1]} · {self.mode}")

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                creationflags=get_subprocess_flags(),
                bufsize=1,
            )
        except Exception as exc:
            return -1, [], "", "", [], f"Не удалось запустить yt-dlp: {exc}"

        with self._lock:
            self._process = proc

        collected_logs: list[str] = []
        final_filepath = ""
        already_downloaded_path = ""
        downloaded_files: list[str] = []
        stream_index = 0
        blocked = ""

        if proc.stdout is not None:
            for raw_line in proc.stdout:
                if self._is_cancelled():
                    kill_process_tree(proc)
                    break

                line = raw_line.strip()
                if not line:
                    continue

                if line.startswith("@@ITEM@@"):
                    payload = line[len("@@ITEM@@") :]
                    parts = payload.split("|", 2)
                    if len(parts) == 3:
                        p_idx, p_cnt, title = parts[0].strip(), parts[1].strip(), parts[2].strip()
                        if title:
                            stream_index = 0
                            self.status_changed.emit("Подготовка загрузки…")
                            self.progress_updated.emit(-1, "—", "")
                            if self.download_playlist and p_idx.isdigit() and p_cnt.isdigit():
                                display = f"[{p_idx}/{p_cnt}] {title}"
                            else:
                                display = title
                            self.title_received.emit(display)
                            self.log_line.emit(f"Название: {display}")
                    continue

                if line.startswith("@@TITLE@@"):
                    title = line[len("@@TITLE@@") :].strip()
                    if title:
                        self.title_received.emit(title)
                        self.log_line.emit(f"Название: {title}")
                    continue

                if line.startswith("@@FILEPATH@@"):
                    fp = line[len("@@FILEPATH@@") :].strip()
                    if fp:
                        final_filepath = fp
                        downloaded_files.append(fp)
                        self.file_downloaded.emit(fp)
                        self.log_line.emit(f"Итоговый файл: {fp}")
                    continue

                if line.startswith("@@PROG@@"):
                    payload = line[len("@@PROG@@") :]
                    self._handle_structured_progress(payload, stream_index)
                    continue

                if line.startswith("@@POST@@"):
                    payload = line[len("@@POST@@") :]
                    self._handle_postprocess(payload)
                    continue

                # Never treat user-controlled titles or filenames as service errors.
                if line.startswith(("ERROR:", "WARNING:", "[download] Got error", "[download] Got HTTP")):
                    blocked = stop_reason(line)
                    if blocked:
                        self.log_line.emit(blocked)
                        kill_process_tree(proc)
                        break
                if line.startswith("[download] Sleeping "):
                    self.status_changed.emit("Пауза перед загрузкой…")
                    self.progress_updated.emit(-1, "—", f"Пауза {self.playlist_pause} с")
                    continue
                collected_logs.append(line)
                self.log_line.emit(line)

                stage = download_stage(line)
                if stage:
                    self.status_changed.emit(stage)
                    self.progress_updated.emit(-1, "—", "")
                elif line.startswith("[download] Destination:"):
                    stream_index += 1
                    if self.mode == "audio":
                        self.status_changed.emit("Загрузка аудиодорожки...")
                    elif stream_index == 1:
                        self.status_changed.emit("Загрузка видеопотока...")
                    else:
                        self.status_changed.emit("Загрузка аудиодорожки...")
                elif "has already been downloaded" in line:
                    m = re.match(r"^\[download\]\s+(.+?)\s+has already been downloaded", line)
                    if m:
                        already_downloaded_path = m.group(1).strip()
                    self.status_changed.emit("Файл уже загружен, обработка...")
                elif line.startswith("[Merger] Merging formats into"):
                    m = re.search(r'Merging formats into "(.+)"', line)
                    if m:
                        final_filepath = m.group(1)
                    self.status_changed.emit("Склейка видео и аудио (FFmpeg)...")
                    self.progress_updated.emit(-1, "—", "Склейка потоков в MP4...")
                elif line.startswith("[ExtractAudio] Destination:"):
                    fp = line.split("Destination:", 1)[1].strip()
                    if fp:
                        final_filepath = fp
                    self.status_changed.emit("Конвертация в MP3 (FFmpeg)...")
                    self.progress_updated.emit(-1, "—", "Кодирование MP3...")

        proc.wait()
        with self._lock:
            self._process = None

        return (
            proc.returncode or 0,
            collected_logs,
            final_filepath,
            already_downloaded_path,
            downloaded_files,
            blocked or None,
        )

    def run(self) -> None:
        with download_slot() as acquired:
            if not acquired:
                self.finished_download.emit(False, BUSY, "", False)
                return
            self._download()

    def _download(self) -> None:
        yt_dlp_path = find_yt_dlp()
        ffmpeg_path = find_ffmpeg()

        if not yt_dlp_path:
            msg = "Не найден yt-dlp (bin/yt-dlp.exe). Проверьте наличие файла в папке bin."
            self.log_line.emit(f"[ОШИБКА] {msg}")
            self.finished_download.emit(False, msg, "", False)
            return

        if not ffmpeg_path:
            msg = "Не найден FFmpeg (bin/ffmpeg.exe). Он нужен для склейки потоков и MP3."
            self.log_line.emit(f"[ОШИБКА] {msg}")
            self.finished_download.emit(False, msg, "", False)
            return

        try:
            Path(self.output_dir).mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            msg = f"Не удалось создать папку сохранения: {exc}"
            self.log_line.emit(f"[ОШИБКА] {msg}")
            self.finished_download.emit(False, msg, "", False)
            return

        _, svc_name, _, _ = detect_media_service(self.url)
        svc_label = svc_name or "сервису"
        self.status_changed.emit(f"Получение информации ({svc_label})...")
        self.progress_updated.emit(-1, "—", f"Подключение к {svc_label}...")

        ret, logs, final_fp, already_fp, dl_files, fatal = self._run_attempt(
            yt_dlp_path, ffmpeg_path, self.cookies_browser, self.cookies_file
        )
        if fatal:
            self.log_line.emit(f"[ОШИБКА] {fatal}")
            self.finished_download.emit(False, fatal, "", False)
            return

        if self._is_cancelled():
            self.log_line.emit("[ОТМЕНА] Загрузка прервана пользователем.")
            self.finished_download.emit(False, "Загрузка отменена.", "", True)
            return

        used_fallback = False
        if (
            ret != 0
            and self.cookies_browser in ("chrome", "edge", "firefox")
            and is_browser_cookie_error("\n".join(logs))
        ):
            used_fallback = True
            b_title = self.cookies_browser.title()
            self.log_line.emit(
                f"[ИНФО] Браузер {b_title} заблокировал базу cookies — автоматически повторяю загрузку без cookies браузера..."
            )
            self.status_changed.emit(f"{b_title} заблокировал cookies — повтор без cookies...")
            self.progress_updated.emit(-1, "—", f"Повторное подключение к {svc_label} без cookies...")
            ret, logs, final_fp, already_fp, dl_files, fatal = self._run_attempt(
                yt_dlp_path, ffmpeg_path, "none", ""
            )
            if fatal:
                self.log_line.emit(f"[ОШИБКА] {fatal}")
                self.finished_download.emit(False, fatal, "", False)
                return
            if self._is_cancelled():
                self.log_line.emit("[ОТМЕНА] Загрузка прервана пользователем.")
                self.finished_download.emit(False, "Загрузка отменена.", "", True)
                return

        if ret == 0:
            result_path = final_fp or already_fp
            note = " (скачано без cookies браузера)" if used_fallback else ""
            if len(dl_files) > 1:
                msg = f"Готово! Скачан плейлист ({len(dl_files)} файлов){note}."
            elif result_path and Path(result_path).is_file():
                msg = f"Готово! Сохранён файл: {Path(result_path).name}{note}"
            else:
                msg = f"Загрузка успешно завершена{note}!"
            self.progress_updated.emit(100, "—", "Готово")
            self.finished_download.emit(True, msg, result_path, False)
        else:
            raw_text = "\n".join(logs)
            human_err = translate_yt_dlp_error(raw_text, ret or 1)
            if used_fallback:
                human_err = (
                    f"{self.cookies_browser.title()} заблокировал cookies, а без них загрузка не удалась: {human_err}"
                )
            self.finished_download.emit(False, human_err, "", False)

    def _handle_structured_progress(self, payload: str, stream_index: int) -> None:
        parts = payload.split("|")
        if len(parts) < 6:
            return
        downloaded = _parse_float(parts[0])
        total = _parse_float(parts[1]) or _parse_float(parts[2])
        speed = _parse_float(parts[3])
        eta = _parse_float(parts[4])
        pct_str = parts[5].strip().replace("%", "")

        percent = -1
        if downloaded is not None and total and total > 0:
            percent = max(0, min(100, int((downloaded / total) * 100)))
        else:
            parsed_pct = _parse_float(pct_str)
            if parsed_pct is not None:
                percent = max(0, min(100, int(parsed_pct)))

        speed_text = format_speed(speed) if speed else "—"

        details: list[str] = []
        if downloaded is not None and total:
            details.append(f"{format_bytes(downloaded)} из {format_bytes(total)}")
        elif downloaded is not None:
            details.append(format_bytes(downloaded))
        if len(parts) >= 8 and parts[6].isdigit() and parts[7].isdigit() and int(parts[6]) > 0:
            details.append(f"фрагмент {parts[6]}/{parts[7]}")
        if eta is not None and eta >= 0:
            details.append(f"осталось {format_eta(eta)}")

        detail_text = " • ".join(details) if details else "Загрузка..."
        if self.mode == "audio" or (len(parts) >= 9 and parts[8] == "none"):
            self.status_changed.emit("Загрузка аудиодорожки...")
        elif stream_index <= 1 or (len(parts) >= 9 and parts[8] != "NA"):
            self.status_changed.emit("Загрузка видеопотока...")
        else:
            self.status_changed.emit("Загрузка аудиодорожки...")

        self.progress_updated.emit(percent, speed_text, detail_text)

    def _handle_postprocess(self, payload: str) -> None:
        parts = payload.split("|")
        pp_name = parts[0].strip().lower() if parts else ""
        if "extractaudio" in pp_name:
            self.status_changed.emit("Конвертация в MP3 (FFmpeg)...")
            self.progress_updated.emit(-1, "—", "Кодирование MP3...")
        elif "merger" in pp_name or "remux" in pp_name:
            self.status_changed.emit("Склейка видео и аудио (FFmpeg)...")
            self.progress_updated.emit(-1, "—", "Склейка потоков в MP4...")
        else:
            self.status_changed.emit("Финальная обработка файла...")
            self.progress_updated.emit(-1, "—", "Обработка...")


class YtDlpUpdateWorker(QThread):
    """Update bundled yt-dlp.exe via `yt-dlp -U`."""

    log_line = Signal(str)
    finished_update = Signal(bool, str, str)  # success, message, version

    def __init__(self, proxy: str = "", parent=None) -> None:
        super().__init__(parent)
        self.proxy = proxy.strip()

    def run(self) -> None:
        yt_dlp_path = find_yt_dlp()
        if not yt_dlp_path:
            self.finished_update.emit(False, "Не найден файл bin/yt-dlp.exe.", "")
            return

        cmd = [str(yt_dlp_path), *ISOLATION, "-U"]
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        if self.proxy:
            cmd.extend(["--proxy", self.proxy])
            env["HTTP_PROXY"] = self.proxy
            env["HTTPS_PROXY"] = self.proxy

        self.log_line.emit(f"$ {' '.join(cmd)}")

        lines: list[str] = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                creationflags=get_subprocess_flags(),
            )
            if proc.stdout:
                for raw in proc.stdout:
                    cleaned = raw.strip()
                    if cleaned:
                        lines.append(cleaned)
                        self.log_line.emit(cleaned)
            proc.wait()
        except Exception as exc:
            self.log_line.emit(f"[ОШИБКА] {exc}")
            self.finished_update.emit(False, f"Не удалось запустить обновление yt-dlp: {exc}", "")
            return

        new_ver = get_yt_dlp_version()
        joined = "\n".join(lines).lower()
        if proc.returncode == 0:
            if "up to date" in joined:
                self.finished_update.emit(
                    True,
                    f"Установлена актуальная версия yt-dlp ({new_ver}).",
                    new_ver,
                )
            else:
                self.finished_update.emit(
                    True,
                    f"yt-dlp успешно обновлён до версии {new_ver}.",
                    new_ver,
                )
        else:
            err = translate_yt_dlp_error("\n".join(lines), proc.returncode or 1)
            self.finished_update.emit(False, err, new_ver)


def get_yt_dlp_version() -> str:
    """Return installed yt-dlp version string, or empty string if unavailable."""
    yt_dlp_path = find_yt_dlp()
    if not yt_dlp_path:
        return ""
    try:
        proc = subprocess.run(
            [str(yt_dlp_path), *ISOLATION, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=get_subprocess_flags(),
            timeout=10,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except Exception:
        pass
    return ""


def sanitize_filename(name: str, fallback: str = "clip") -> str:
    """Remove Windows-forbidden filename characters and trim whitespace/dots."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (name or "").strip())
    cleaned = cleaned.strip(" .")
    return cleaned or fallback


def format_time_ms(ms: int, include_tenths: bool = True) -> str:
    """Format milliseconds as MM:SS.d or H:MM:SS.d."""
    safe = max(0, int(ms))
    total_tenths = round(safe / 100.0)
    tenths = total_tenths % 10
    total_sec = total_tenths // 10
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        base = f"{hours}:{minutes:02d}:{secs:02d}"
    else:
        base = f"{minutes:02d}:{secs:02d}"
    return f"{base}.{tenths}" if include_tenths else base


def format_time_for_filename(ms: int) -> str:
    """Format milliseconds for safe filenames like 00-15 or 1-02-15."""
    safe = max(0, int(ms))
    total_sec = safe // 1000
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}-{minutes:02d}-{secs:02d}"
    return f"{minutes:02d}-{secs:02d}"


def parse_time_to_ms(text: str) -> Optional[int]:
    """Parse flexible user timestamp (SS, MM:SS, HH:MM:SS, with '.' or ',' decimals) to ms."""
    s = (text or "").strip().replace(",", ".")
    if not s:
        return None
    parts = s.split(":")
    try:
        if len(parts) == 1:
            sec = float(parts[0])
            return max(0, int(round(sec * 1000)))
        if len(parts) == 2:
            mins = int(parts[0])
            secs = float(parts[1])
            if mins < 0 or secs < 0:
                return None
            return int(round((mins * 60 + secs) * 1000))
        if len(parts) == 3:
            hrs = int(parts[0])
            mins = int(parts[1])
            secs = float(parts[2])
            if hrs < 0 or mins < 0 or secs < 0:
                return None
            return int(round((hrs * 3600 + mins * 60 + secs) * 1000))
    except ValueError:
        return None
    return None


class WaveformWorker(QThread):
    """Compute a lightweight normalized amplitude waveform via FFmpeg PCM decoding."""

    waveform_ready = Signal(list, int, bool, str)  # peaks (0..1), duration_ms, has_audio, error_msg

    def __init__(self, file_path: str, num_bars: int = 720, parent=None) -> None:
        super().__init__(parent)
        self.file_path = file_path
        self.num_bars = max(100, int(num_bars))
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._process: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            proc = self._process
        if proc is not None:
            kill_process_tree(proc)

    def run(self) -> None:
        src = Path(self.file_path)
        if not src.is_file():
            self.waveform_ready.emit([], 0, False, "Файл не найден.")
            return

        ffmpeg_path = find_ffmpeg()
        ffprobe_path = find_ffprobe()
        if not ffmpeg_path:
            self.waveform_ready.emit([], 0, False, "Не найден FFmpeg в папке bin/.")
            return

        duration_sec, has_audio = probe_media_info(src, ffprobe_path)
        if not has_audio:
            self.waveform_ready.emit([], 0, False, "В выбранном файле нет аудиодорожки.")
            return

        duration_ms = int(round((duration_sec or 0.0) * 1000))
        if self._cancel_event.is_set():
            return

        # Choose sample rate inversely proportional to duration to stay super fast even on long files
        sample_rate = 4000
        if duration_sec and duration_sec > 1800:  # > 30 min
            sample_rate = 1000
        elif duration_sec and duration_sec > 600:  # > 10 min
            sample_rate = 2000

        cmd = [
            str(ffmpeg_path),
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "s16le",
            "pipe:1",
        ]

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=get_subprocess_flags(),
            )
        except Exception as exc:
            self.waveform_ready.emit([], duration_ms, True, f"Не удалось построить волну: {exc}")
            return

        with self._lock:
            self._process = proc

        # Stream PCM chunks and aggregate into buckets without holding huge buffers in RAM
        expected_samples = max(self.num_bars, int((duration_sec or 1.0) * sample_rate))
        # Use dynamic bucket list if duration was unknown
        raw_peaks: list[int] = []
        chunk_samples = max(1, expected_samples // self.num_bars)
        chunk_bytes = chunk_samples * 2
        remainder = b""
        total_samples = 0

        try:
            assert proc.stdout is not None
            while not self._cancel_event.is_set():
                data = proc.stdout.read(max(4096, chunk_bytes))
                if not data:
                    break
                buf = remainder + data
                usable = (len(buf) // 2) * 2
                remainder = buf[usable:]
                if usable == 0:
                    continue

                samples = array.array("h")
                samples.frombytes(buf[:usable])
                n = len(samples)
                total_samples += n

                pos = 0
                while pos < n:
                    seg = samples[pos : pos + chunk_samples]
                    if seg:
                        peak = max(abs(min(seg)), abs(max(seg)))
                        raw_peaks.append(peak)
                    pos += chunk_samples
        except Exception:
            pass

        proc.wait()
        with self._lock:
            self._process = None

        if self._cancel_event.is_set():
            return

        if duration_ms <= 0 and total_samples > 0:
            duration_ms = int(round((total_samples / sample_rate) * 1000))

        if not raw_peaks:
            self.waveform_ready.emit([], duration_ms, True, "")
            return

        # Resample raw_peaks down/up to exact self.num_bars
        m = len(raw_peaks)
        target = self.num_bars
        if m > target:
            bars: list[float] = []
            step = m / target
            for i in range(target):
                lo = int(i * step)
                hi = max(lo + 1, int((i + 1) * step))
                bars.append(float(max(raw_peaks[lo:hi])))
        else:
            bars = [float(v) for v in raw_peaks]

        max_peak = max(bars) if bars else 1.0
        if max_peak <= 0:
            norm = [0.05 for _ in bars]
        else:
            norm = [max(0.03, min(1.0, v / max_peak)) for v in bars]

        self.waveform_ready.emit(norm, duration_ms, True, "")


class AudioTrimWorker(QThread):
    """Trim a selected segment [start_ms, end_ms] from audio/video and save as MP3 via FFmpeg."""

    progress_updated = Signal(int, str)  # percent, status_text
    log_line = Signal(str)
    finished_trim = Signal(bool, str, str, bool)  # success, message, output_path, cancelled

    def __init__(
        self,
        src_path: str,
        start_ms: int,
        end_ms: int,
        bitrate: int,
        output_dir: str,
        output_name: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.src_path = src_path
        self.start_ms = max(0, int(start_ms))
        self.end_ms = max(0, int(end_ms))
        self.bitrate = bitrate
        self.output_dir = output_dir
        self.output_name = output_name
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._process: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        self._cancel_event.set()
        with self._lock:
            proc = self._process
        if proc is not None:
            kill_process_tree(proc)

    def run(self) -> None:
        ffmpeg_path = find_ffmpeg()
        if not ffmpeg_path:
            msg = "Не найден FFmpeg (bin/ffmpeg.exe). Проверьте папку bin/."
            self.log_line.emit(f"[ОШИБКА] {msg}")
            self.finished_trim.emit(False, msg, "", False)
            return

        src = Path(self.src_path)
        if not safe_is_file(src):
            msg = "Исходный файл не найден."
            self.log_line.emit(f"[ОШИБКА] {msg}")
            self.finished_trim.emit(False, msg, "", False)
            return

        clip_ms = self.end_ms - self.start_ms
        if clip_ms < 100:
            msg = "Выбран слишком короткий фрагмент (меньше 0.1 сек). Расширьте границы."
            self.finished_trim.emit(False, msg, "", False)
            return

        out_dir = Path(self.output_dir)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            msg = f"Не удалось создать папку сохранения: {exc}"
            self.log_line.emit(f"[ОШИБКА] {msg}")
            self.finished_trim.emit(False, msg, "", False)
            return

        raw_name = self.output_name.strip()
        if raw_name.lower().endswith(".mp3"):
            raw_name = raw_name[:-4]
        default_stem = f"{src.stem}_{format_time_for_filename(self.start_ms)}_{format_time_for_filename(self.end_ms)}"
        clean_stem = sanitize_filename(raw_name, fallback=default_stem)
        out_path = make_unique_path(out_dir / f"{clean_stem}.mp3")

        start_sec = self.start_ms / 1000.0
        clip_sec = clip_ms / 1000.0

        # Hybrid seek: fast coarse seek before -i, sample-accurate fine seek after -i
        cmd = [str(ffmpeg_path), "-y", "-hide_banner", "-loglevel", "error"]
        if start_sec > 5.0:
            coarse = start_sec - 2.0
            cmd.extend(["-ss", f"{coarse:.3f}", "-i", str(src), "-ss", "2.000"])
        else:
            cmd.extend(["-i", str(src), "-ss", f"{start_sec:.3f}"])

        cmd.extend(
            [
                "-t",
                f"{clip_sec:.3f}",
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                f"{self.bitrate}k",
                "-id3v2_version",
                "3",
                "-progress",
                "pipe:1",
                "-nostats",
                str(out_path),
            ]
        )

        self.log_line.emit(f"$ {' '.join(cmd)}")
        self.progress_updated.emit(0, "Вырезаем и сохраняем фрагмент...")

        stderr_lines: list[str] = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=get_subprocess_flags(),
                bufsize=1,
            )
        except Exception as exc:
            msg = f"Не удалось запустить FFmpeg: {exc}"
            self.log_line.emit(f"[ОШИБКА] {msg}")
            self.finished_trim.emit(False, msg, "", False)
            return

        with self._lock:
            self._process = proc

        def _read_stderr(pipe) -> None:
            try:
                for line in pipe:
                    cleaned = line.rstrip()
                    if cleaned:
                        stderr_lines.append(cleaned)
            except Exception:
                pass

        err_thread = threading.Thread(target=_read_stderr, args=(proc.stderr,), daemon=True)
        err_thread.start()

        last_pct = -1
        if proc.stdout is not None:
            for raw_line in proc.stdout:
                if self._cancel_event.is_set():
                    kill_process_tree(proc)
                    break
                line = raw_line.strip()
                if not line or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                current_sec: Optional[float] = None
                if key == "out_time_us":
                    try:
                        us = int(val)
                        if us >= 0:
                            current_sec = us / 1_000_000.0
                    except ValueError:
                        pass
                elif key == "out_time" and val != "N/A":
                    current_sec = parse_ffmpeg_time_to_seconds(val)

                if current_sec is not None and clip_sec > 0:
                    pct = max(0, min(99, int((current_sec / clip_sec) * 100)))
                    if pct != last_pct:
                        last_pct = pct
                        self.progress_updated.emit(pct, f"Сохранение фрагмента… {pct}%")

        proc.wait()
        err_thread.join(timeout=2)
        with self._lock:
            self._process = None

        if self._cancel_event.is_set():
            try:
                if out_path.is_file():
                    out_path.unlink()
            except Exception:
                pass
            self.log_line.emit("[ОТМЕНА] Сохранение фрагмента прервано.")
            self.finished_trim.emit(False, "Сохранение фрагмента отменено.", "", True)
            return

        if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
            self.progress_updated.emit(100, "Готово")
            self.log_line.emit(f"[ГОТОВО] {out_path}")
            self.finished_trim.emit(
                True,
                f"Фрагмент сохранён: {out_path.name} ({format_time_ms(clip_ms)})",
                str(out_path),
                False,
            )
        else:
            try:
                if out_path.is_file():
                    out_path.unlink()
            except Exception:
                pass
            raw_err = "\n".join(stderr_lines)
            for eline in stderr_lines:
                self.log_line.emit(f"[FFmpeg] {eline}")
            human_err = translate_ffmpeg_error(raw_err, proc.returncode or 1)
            self.finished_trim.emit(False, human_err, "", False)
