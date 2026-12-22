"""Shared, profile-specific MCP permissions. No server imports in the desktop process."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .config import (
    DEV_MODE, MCP_FOLDERS, MEDIA_EXTENSIONS, AppSettings, get_app_dir, get_assets_dir, safe_is_file,
)

INSTANCE_KEY = "WhiteWolf_PrismTools_SingleInstance_v1" + ("_dev" if DEV_MODE else "")
SKILL_URI = "prismtools://skills/prismtools/SKILL.md"


def skill_dir() -> Path:
    return get_assets_dir() / "skills" / "prismtools"


def skill_text() -> str:
    return (skill_dir() / "SKILL.md").read_text(encoding="utf-8")


def launch_config() -> tuple[str, list[str]]:
    if getattr(sys, "frozen", False):
        return str(get_app_dir() / "PrismTools-MCP.exe"), []
    python = Path(sys.executable).with_name("python.exe") if sys.platform == "win32" else Path(sys.executable)
    return str(python), [str(get_app_dir() / "prism_mcp.py")] + (["--dev"] if DEV_MODE else [])


def client_config(fmt: str) -> str:
    command, args = launch_config()
    entry = {"command": command, "args": args}
    if fmt == "toml":
        lines = [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in entry.items()]
        return "\n".join(["[mcp_servers.prismtools]", *lines, "tool_timeout_sec = 600"])
    return json.dumps({"mcpServers": {"prismtools": entry}}, ensure_ascii=False, indent=2)


def folder_path(settings: AppSettings, folder: str) -> Path:
    if not settings.mcp_enabled or folder not in MCP_FOLDERS or folder not in settings.mcp_folders:
        raise ValueError("Folder access is disabled in PrismTools MCP settings.")
    path = Path(settings.get_category_dir(folder))
    if not path.is_absolute():
        raise ValueError("Configure an absolute media folder in PrismTools.")
    return path.resolve()


def media_path(settings: AppSettings, folder: str, name: str, *, allow_gif: bool = False) -> Path:
    root = folder_path(settings, folder)
    extensions = MEDIA_EXTENSIONS | {".gif"} if allow_gif else MEDIA_EXTENSIONS
    if (not name or name != name.strip() or any(char in name for char in "/\\:\0")
            or Path(name).suffix.lower() not in extensions or Path(name).is_reserved()):
        raise ValueError("Choose an audio or video filename returned by list_media.")
    path = root / name
    if path.is_symlink() or path.resolve().parent != root or not safe_is_file(path):
        raise ValueError("File is missing or outside the selected folder.")
    return path


def notify_library(category: str, folder: str, name: str) -> None:
    """Best effort. The desktop application does not have to be running."""
    from PySide6.QtNetwork import QLocalSocket

    socket = QLocalSocket()
    socket.connectToServer(INSTANCE_KEY)
    if socket.waitForConnected(200):
        message = json.dumps([category, folder, name], ensure_ascii=False)
        socket.write(b"MEDIA " + message.encode("utf-8") + b"\n")
        socket.flush()
        if socket.bytesToWrite():
            socket.waitForBytesWritten(250)
        socket.waitForReadyRead(500)
        socket.disconnectFromServer()


def register_output(window, payload: bytes) -> None:
    try:
        category, folder, name = json.loads(payload)
        if category not in ("rec", "trim", "mp3", "yt") or not isinstance(name, str):
            return
        path = media_path(window.settings, folder, name, allow_gif=category == "rec")
    except (TypeError, ValueError, RuntimeError, OSError):
        return
    window.media_library.register_file(category, str(path))
