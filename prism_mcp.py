"""Local PrismTools MCP server. stdin/stdout belong exclusively to the client."""

from __future__ import annotations

from contextlib import redirect_stdout
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, urlsplit

from mcp.server.fastmcp import FastMCP
from PySide6.QtCore import QCoreApplication, Qt

from app import config
from app.mcp_access import SKILL_URI, folder_path, media_path, notify_library, skill_text
from app.tab_video import VideoCompressWorker, probe_video_details
from app.download_safety import CHALLENGE, download_slot, run_guarded, stop_reason
from app.workers import AudioExtractWorker, AudioTrimWorker, build_yt_dlp_command

mcp = FastMCP("PrismTools", instructions=(
    f"The shared PrismTools skill is available at {SKILL_URI} or via get_skill. "
    "Use list_folders, then list_media and media_info. Pass the folder ID and a single filename. "
    "Times are seconds. Confirm the requested range with the user when ambiguous."
))


def _settings(tool: str = "") -> config.AppSettings:
    # Read on every call so a running client immediately loses revoked permissions.
    settings = config.load_settings()
    if not settings.mcp_enabled:
        raise ValueError("MCP is disabled. Open Quick Start > MCP in PrismTools and enable access.")
    if tool and (tool not in settings.mcp_tools or not settings.is_module_enabled(tool)):
        raise ValueError("This tool is disabled in PrismTools.")
    return settings


@mcp.tool()
@mcp.resource(SKILL_URI, name="PrismTools SKILL.md", mime_type="text/markdown")
def get_skill() -> str:
    """Read the bundled PrismTools skill for choosing tools and chaining media results."""
    _settings()
    return skill_text()


@mcp.tool()
def list_folders() -> dict[str, Any]:
    """List permitted PrismTools folder IDs and absolute paths, including custom destinations."""
    settings = _settings()
    folders = {key: str(folder_path(settings, key)) for key in settings.mcp_folders}
    return {"folders": folders, "audio_clip_mode": settings.trim_output_mode,
            "video_clip_mode": settings.video_output_mode, "video_output_mode": settings.video_output_mode,
            "mp3_output_mode": settings.mp3_output_mode}


@mcp.tool()
def list_media(folder: str, limit: int = 30, offset: int = 0) -> dict[str, Any]:
    """List recent media in one allowed folder. Non-recursive, newest first, max 100 per page."""
    root = folder_path(_settings(), folder)
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Use limit 1..100 and offset >= 0.")
    items = []
    if config.safe_is_dir(root):
        for path in root.iterdir():
            if path.suffix.lower() not in config.MEDIA_EXTENSIONS | config.IMAGE_EXTENSIONS:
                continue
            try:
                if path.is_symlink() or not config.safe_is_file(path) or path.resolve().parent != root:
                    continue
                stat = path.stat()
                items.append({"name": path.name, "bytes": stat.st_size, "modified": stat.st_mtime})
            except OSError:
                continue
    items.sort(key=lambda i: (-i["modified"], i["name"]))
    return {"folder": folder, "total": len(items), "files": items[offset:offset + limit]}


@mcp.tool()
def media_info(folder: str, name: str) -> dict[str, Any]:
    """Get duration in seconds, dimensions, size and audio presence for an audio/video file."""
    path = media_path(_settings(), folder, name)
    return _probe(path)


def _probe(path: Path) -> dict[str, Any]:
    info = probe_video_details(path, config.find_ffprobe())
    if info["duration"] <= 0:
        raise ValueError("Cannot determine media duration. Check the file and FFprobe.")
    return info


def _result(settings, category: str, folder: str, path: Path) -> dict[str, Any]:
    output = media_path(settings, folder, path.name, allow_gif=category == "rec")
    if output != path.resolve():
        raise ValueError("Unexpected result path.")
    notify_library(category, folder, output.name)
    return {"folder": folder, "name": output.name, "path": str(output), "bytes": output.stat().st_size}


def _export(settings: config.AppSettings, category: str, dest: str, worker) -> dict[str, Any]:
    """Run one desktop encoder synchronously, without starting a GUI event loop."""
    results = []
    if isinstance(worker, AudioExtractWorker):
        worker.file_finished.connect(
            lambda _, state, message, path: results.append((state == "done", message, path)),
            Qt.ConnectionType.DirectConnection,
        )
    else:
        finished = worker.finished_trim if isinstance(worker, AudioTrimWorker) else worker.finished_work
        finished.connect(lambda ok, message, path, *_: results.append((ok, message, path)),
                         Qt.ConnectionType.DirectConnection)
    worker.run()
    if not results or not results[0][0]:
        raise ValueError(results[0][1] if results else "Media export failed.")
    return _result(settings, category, dest, Path(results[0][2]))


def _video_path(settings: config.AppSettings, folder: str, name: str) -> Path:
    src = media_path(settings, folder, name)
    if src.suffix.lower() not in config.VIDEO_EXTENSIONS:
        raise ValueError("Select a video file.")
    return src


@mcp.tool()
def video_to_mp3(folder: str, name: str, bitrate: Literal[128, 192, 256, 320] | None = None) -> dict[str, Any]:
    """Extract the full soundtrack of one video to a new MP3. Bitrate in kbps defaults to the app setting."""
    settings = _settings("mp3")
    src = _video_path(settings, folder, name)
    dest = folder if settings.mp3_output_mode == "source" else "mp3"
    out = folder_path(settings, dest)
    worker = AudioExtractWorker([str(src)], bitrate or settings.mp3_bitrate, False, str(out))
    return _export(settings, "mp3", dest, worker)


@mcp.tool()
def compress_video(
    folder: str, name: str,
    preset: Literal["balanced", "compact720", "tg20", "hq", "gif"] = "balanced",
    mute: bool = False,
) -> dict[str, Any]:
    """Encode a complete video as a new MP4 or silent GIF. compact720 limits height, tg20 targets
    19 MB (not guaranteed), balanced keeps resolution, hq favors quality. Set mute to remove audio."""
    settings = _settings("compress")
    src = _video_path(settings, folder, name)
    dest = folder if settings.video_output_mode == "source" else "video"
    out = folder_path(settings, dest)
    info = _probe(src)
    if not info["width"] or not info["height"]:
        raise ValueError("This file has no video track.")
    worker = VideoCompressWorker(str(src), str(out), preset, None, None, mute, info["duration"])
    return _export(settings, "rec", dest, worker)


def _trim(folder: str, name: str, start: float, end: float, *, video: bool, mute: bool = False) -> dict[str, Any]:
    settings = _settings("video_trim" if video else "trim")
    src = _video_path(settings, folder, name) if video else media_path(settings, folder, name)
    info = _probe(src)
    if not video and not info["has_audio"]:
        raise ValueError("This file has no audio track.")
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= info["duration"]
            and round(end * 1000) - round(start * 1000) >= 100):
        raise ValueError(f"Choose at least 0.1 seconds within 0..{info['duration']}.")
    mode = settings.video_output_mode if video else settings.trim_output_mode
    dest = folder if mode == "source" else ("video" if video else "trim")
    out = str(folder_path(settings, dest))
    if video:
        worker = VideoCompressWorker(str(src), out, "hq", start, end, mute, info["duration"],
                                     output_name=f"{src.stem}_{round(start*1000)}-{round(end*1000)}")
    else:
        worker = AudioTrimWorker(str(src), round(start * 1000), round(end * 1000),
                                 settings.trim_bitrate, out, "")
    return _export(settings, "rec" if video else "trim", dest, worker)


@mcp.tool()
def trim_audio(folder: str, name: str, start: float, end: float) -> dict[str, Any]:
    """Save a new MP3 clip from an audio or video file. Start and end are absolute seconds."""
    return _trim(folder, name, start, end, video=False)


@mcp.tool()
def trim_video(folder: str, name: str, start: float, end: float, mute: bool = False) -> dict[str, Any]:
    """Save a new MP4 clip. Start and end are absolute seconds. Set mute to remove the soundtrack."""
    return _trim(folder, name, start, end, video=True, mute=mute)


def _youtube_url(url: str) -> str:
    parts = urlsplit(url.strip())
    video_id = ""
    if parts.scheme == "https" and parts.netloc.lower() in ("youtu.be", "www.youtu.be"):
        video_id = parts.path.strip("/")
    elif parts.scheme == "https" and parts.netloc.lower() in (
            "youtube.com", "www.youtube.com", "music.youtube.com", "m.youtube.com"):
        if parts.path == "/watch":
            video_id = parse_qs(parts.query).get("v", [""])[0]
        elif parts.path.startswith(("/shorts/", "/embed/", "/live/")):
            video_id = parts.path.rstrip("/").split("/")[-1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Provide one HTTPS YouTube video URL.")
    return "https://www.youtube.com/watch?v=" + video_id


@mcp.tool()
def download_youtube(url: str, mode: Literal["video", "audio"] = "video") -> dict[str, Any]:
    """Download one public YouTube video or its MP3 audio into the configured yt folder, without cookies."""
    settings = _settings("yt")
    canonical = _youtube_url(url)
    folder = folder_path(settings, "yt")
    downloader, encoder = config.find_yt_dlp(), config.find_ffmpeg()
    if not downloader or not encoder:
        raise ValueError("Install yt-dlp and FFmpeg for PrismTools.")
    folder.mkdir(parents=True, exist_ok=True)
    cmd = build_yt_dlp_command(downloader, encoder, canonical, mode, settings.yt_quality,
                               settings.yt_audio_bitrate, str(folder), proxy=settings.yt_proxy)
    cmd[cmd.index("--progress")] = "--no-progress"
    cmd[cmd.index("--no-quiet")] = "--quiet"
    cmd[1:1] = ["--no-overwrites", "--match-filter", "!is_live"]
    cmd[cmd.index("-o") + 1] = str(folder / "%(title).140s [%(id)s].%(ext)s")
    with download_slot() as acquired:
        if not acquired:
            raise ValueError("Another PrismTools preview or download is running. Wait for it to finish.")
        try:
            run = run_guarded(cmd, timeout=570)
        except subprocess.TimeoutExpired:
            raise ValueError("Download timed out.") from None
    reason = stop_reason(run.stderr or "")
    if reason:
        detail = "CAPTCHA" if reason == CHALLENGE else "HTTP 429"
        raise ValueError(f"Download stopped ({detail}). Do not retry automatically.")
    paths = [line.removeprefix("@@FILEPATH@@") for line in run.stdout.splitlines()
             if line.startswith("@@FILEPATH@@")]
    if run.returncode or not paths:
        raise ValueError("Download failed. Check public availability and the installed yt-dlp version.")
    return _result(settings, "yt", "yt", Path(paths[-1]))


if __name__ == "__main__":
    app = QCoreApplication(sys.argv)
    # The SDK closes its UTF-8 wrapper on EOF. Keep the original stdout available
    # for PyInstaller's final flush after the client disconnects.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8") as stream, redirect_stdout(stream):
        mcp.run(transport="stdio")
