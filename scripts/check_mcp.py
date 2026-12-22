"""Run an actual MCP client and server against an isolated disposable profile."""

import argparse
import asyncio
from dataclasses import asdict
from datetime import timedelta
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import config
import prism_mcp


async def check(temp, bundle):
    profile = temp / ("settings.json" if bundle else "settings.dev.json")
    settings = config.AppSettings(workspace_configured=True, workspace_root=str(temp / "media"),
                                  video_output_mode="custom", video_custom_dir=str(temp / "Экспорт"))
    settings.ensure_workspace_folders()
    src = Path(settings.get_recordings_dir()) / "Тест 01.mp4"
    subprocess.run([config.find_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=blue:s=160x96:r=25",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-c:v", "libx264", "-c:a", "aac",
                    str(src)], check=True, timeout=20, creationflags=config.get_subprocess_flags())
    original = src.read_bytes()

    def save():
        profile.write_text(json.dumps(asdict(settings), ensure_ascii=False), encoding="utf-8")

    save()
    if bundle:
        # Do not modify the built application or launch a desktop instance.
        exe = temp / "PrismTools-MCP.exe"
        shutil.copy2(bundle / exe.name, exe)
        shutil.copytree(bundle / "_internal", temp / "_internal")
        command, args = str(exe), []
    else:
        # A unique IPC name keeps test results away from a running production or DEV window.
        shutil.copytree(ROOT / "app", temp / "app", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(ROOT / "prism_mcp.py", temp)
        command = sys.executable
        args = ["-B", "-c", "import app.mcp_access as m,runpy; m.INSTANCE_KEY='PrismTools-Test-Only'; "
                "runpy.run_path('prism_mcp.py',run_name='__main__')", "--dev"]
    params = StdioServerParameters(command=command, args=args, cwd=str(temp),
                                   env={"PATH": str(ROOT / "bin") + os.pathsep + os.environ["PATH"]})
    async with stdio_client(params) as pipes, ClientSession(*pipes, read_timeout_seconds=timedelta(seconds=40)) as client:
        await client.initialize()
        tools = {t.name for t in (await client.list_tools()).tools}
        assert tools == {"list_folders", "list_media", "media_info", "trim_audio", "trim_video", "download_youtube"}

        async def call(tool, fail=False, **kwargs):
            reply = await client.call_tool(tool, kwargs)
            assert reply.isError == fail, (tool, reply.content)
            return reply.structuredContent

        await call("list_folders", fail=True)
        settings.mcp_enabled = True
        save()
        folders = (await call("list_folders"))["folders"]
        assert set(folders) == set(config.MCP_FOLDERS), folders
        assert Path(folders["video"]) == (temp / "Экспорт").resolve(), (folders, temp)
        files = (await call("list_media", folder="rec"))["files"]
        assert files[0]["name"] == src.name
        media = dict(folder="rec", name=src.name)
        assert (await call("media_info", **media))["duration"] == 2
        for bad in ("../x.mp4", str(src), "a.mp4:stream.mp4", "settings.json"):
            await call("media_info", fail=True, folder="rec", name=bad)
        await call("list_media", fail=True, folder="unknown")
        await call("download_youtube", fail=True, url="https://example.invalid/video")
        await call("trim_audio", fail=True, **media, start=0, end=3)
        settings.mcp_folders.remove("video")
        save()
        await call("trim_video", fail=True, **media, start=0, end=1)
        settings.mcp_folders.append("video")
        settings.mcp_tools.remove("trim")
        save()
        await call("trim_audio", fail=True, **media, start=0, end=1)
        settings.mcp_tools.append("trim")
        save()
        if not bundle:
            for tool, dest in [("trim_audio", "trim"), ("trim_video", "video")]:
                result = await call(tool, **media, start=0.2, end=1.2)
                assert result["folder"] == dest and Path(result["path"]).parent == Path(folders[dest])
                details = await call("media_info", folder=dest, name=result["name"])
                assert .90 < details["duration"] < 1.1 and details["has_audio"], details
                print(tool, result["name"], details)
            settings.video_output_mode = "source"
            save()
            muted = await call("trim_video", **media, start=0.2, end=1.2, mute=True)
            assert muted["folder"] == "rec"
            assert not (await call("media_info", folder="rec", name=muted["name"]))["has_audio"]
        settings.mcp_enabled = False
        save()
        await call("list_media", fail=True, folder="rec")
        assert original == src.read_bytes()

    # Exercise the actual downloader arguments and output handling without network traffic.
    settings.mcp_enabled = True
    target = Path(settings.get_youtube_dir()) / "Sample.mp4"
    target.write_bytes(original)
    with patch.object(config, "get_settings_path", return_value=profile), \
            patch.object(prism_mcp, "_settings", return_value=settings), \
            patch.object(prism_mcp, "notify_library") as notify, \
            patch("prism_mcp.subprocess.run") as process:
        process.return_value = subprocess.CompletedProcess([], 0, f"@@FILEPATH@@{target}\n")
        assert prism_mcp.download_youtube("https://youtu.be/abcdefghijk?list=x")["name"] == target.name
        cmd = process.call_args.args[0]
        assert cmd[-1] == "https://www.youtube.com/watch?v=abcdefghijk"
        assert "--no-playlist" in cmd and "--ignore-config" in cmd and "--cookies" not in cmd
        notify.assert_called_once_with("yt", "yt", target.name)
    print("MCP passed", "bundle" if bundle else "source")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args()
    paths = [ROOT / "settings.json", ROOT / "settings.dev.json"]
    backups = {path: path.read_bytes() for path in paths if config.safe_is_file(path)}
    try:
        with TemporaryDirectory() as tmp:
            asyncio.run(check(Path(tmp), args.bundle))
    finally:
        for path, data in backups.items():
            if not path.exists():
                path.write_bytes(data)
            assert path.read_bytes() == data
