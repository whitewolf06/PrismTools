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
from app.mcp_access import folder_path, media_path, notify_library
from app.tab_video import VideoCompressWorker, probe_video_details
from app.workers import AudioTrimWorker, build_yt_dlp_command

mcp = FastMCP("PrismTools", instructions=(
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
def list_folders() -> dict[str, Any]:
    """List permitted PrismTools folder IDs and absolute paths, including custom destinations."""
    settings = _settings()
    folders = {key: str(folder_path(settings, key)) for key in settings.mcp_folders}
    return {"folders": folders, "audio_clip_mode": settings.trim_output_mode,
            "video_clip_mode": settings.video_output_mode}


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
    output = media_path(settings, folder, path.name)
    if output != path.resolve():
        raise ValueError("Unexpected result path.")
    notify_library(category, folder, output.name)
    return {"folder": folder, "name": output.name, "path": str(output), "bytes": output.stat().st_size}


def _trim(folder: str, name: str, start: float, end: float, *, video: bool, mute: bool = False) -> dict[str, Any]:
    settings = _settings("video_trim" if video else "trim")
    src = media_path(settings, folder, name)
    if video and src.suffix.lower() not in config.VIDEO_EXTENSIONS:
        raise ValueError("Select a video file.")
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
        finished = worker.finished_work
    else:
        worker = AudioTrimWorker(str(src), round(start * 1000), round(end * 1000),
                                 settings.trim_bitrate, out, "")
        finished = worker.finished_trim
    # Reuse the exact desktop encoders. No UI or Qt event loop is required.
    results = []
    finished.connect(lambda ok, message, path, *_: results.append((ok, message, path)),
                     Qt.ConnectionType.DirectConnection)
    worker.run()
    if not results or not results[0][0]:
        raise ValueError(results[0][1] if results else "Clip export failed.")
    return _result(settings, "rec" if video else "trim", dest, Path(results[0][2]))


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
    cmd[1:1] = ["--ignore-config", "--no-plugin-dirs", "--no-overwrites", "--no-progress",
                "--match-filter", "!is_live"]
    cmd[cmd.index("-o") + 1] = str(folder / "%(title).140s [%(id)s].%(ext)s")
    try:
        run = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                             errors="replace", timeout=570, creationflags=config.get_subprocess_flags())
    except subprocess.TimeoutExpired:
        raise ValueError("Download timed out.") from None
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
