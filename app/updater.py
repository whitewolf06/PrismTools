"""Lightweight GitHub Releases auto-updater for PrismTools (0% idle CPU, async QThread)."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from .config import APP_NAME, APP_VERSION, get_subprocess_flags
from .releases import latest_release, normalize_github_repo


def parse_semver(version_str: str) -> tuple[int, int, int]:
    """Parse 'v1.2.3' or '1.2.3-beta' into (1, 2, 3)."""
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", (version_str or "").strip())
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    return parse_semver(latest) > parse_semver(current)


def _build_opener(proxy: str = "") -> urllib.request.OpenerDirector:
    handlers = []
    clean = (proxy or "").strip()
    if clean.startswith(("http://", "https://")):
        handlers.append(urllib.request.ProxyHandler({"http": clean, "https": clean}))
    return urllib.request.build_opener(*handlers)


class UpdateCheckWorker(QThread):
    """Query GitHub Releases API for the latest PrismTools release."""

    check_finished = Signal(bool, dict, str)  # ok, info_dict, error_message

    def __init__(self, repo: str, proxy: str = "", parent=None, *, automatic: bool = False) -> None:
        super().__init__(parent)
        self.repo = normalize_github_repo(repo)
        self.proxy = proxy.strip()
        self.automatic = automatic

    def run(self) -> None:
        try:
            release = latest_release(self.repo, _build_opener(self.proxy), automatic=self.automatic)
        except RuntimeError as exc:
            self.check_finished.emit(False, {}, str(exc))
            return
        except Exception:
            self.check_finished.emit(False, {}, "Не удалось определить последний релиз на GitHub.")
            return

        asset = release.get("setup") or release.get("portable") or {}
        self.check_finished.emit(True, {
            "has_update": is_newer_version(release["version"]),
            "current_version": APP_VERSION,
            "latest_version": release["version"],
            "tag": release["tag"],
            "html_url": release["html_url"],
            "asset_name": asset.get("asset_name", ""),
            "asset_url": asset.get("download_url", ""),
            "asset_size": asset.get("size", 0),
        }, "")


class UpdateDownloadWorker(QThread):
    """Download a GitHub Release installer asset with live progress reporting."""

    progress_changed = Signal(int, str)  # percent (0..100), status_text
    download_finished = Signal(bool, str, str)  # ok, local_path, error_message

    def __init__(self, asset_url: str, asset_name: str, proxy: str = "", parent=None) -> None:
        super().__init__(parent)
        self.asset_url = asset_url.strip()
        self.asset_name = asset_name.strip() or f"{APP_NAME}-Setup.exe"
        self.proxy = proxy.strip()
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        if not self.asset_url:
            self.download_finished.emit(False, "", "В релизе не найден файл установщика.")
            return

        dest_dir = Path(tempfile.gettempdir()) / f"{APP_NAME}_Updates"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / self.asset_name

        try:
            opener = _build_opener(self.proxy)
            req = urllib.request.Request(
                self.asset_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
            with opener.open(req, timeout=25) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                with open(dest_path, "wb") as f:
                    while True:
                        if self._cancelled:
                            break
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if total > 0:
                            pct = max(0, min(99, int((done / total) * 100)))
                            mb_done = done / (1024 * 1024)
                            mb_tot = total / (1024 * 1024)
                            self.progress_changed.emit(pct, f"Загрузка: {mb_done:.1f} / {mb_tot:.1f} МБ")
                        else:
                            mb_done = done / (1024 * 1024)
                            self.progress_changed.emit(50, f"Загрузка: {mb_done:.1f} МБ")
        except Exception as exc:
            try:
                if dest_path.is_file():
                    dest_path.unlink()
            except OSError:
                pass
            self.download_finished.emit(False, "", f"Ошибка загрузки обновления: {exc}")
            return

        if self._cancelled:
            try:
                if dest_path.is_file():
                    dest_path.unlink()
            except OSError:
                pass
            self.download_finished.emit(False, "", "Загрузка обновления отменена.")
            return

        self.progress_changed.emit(100, "Загрузка завершена")
        self.download_finished.emit(True, str(dest_path), "")


def launch_downloaded_installer(installer_path: str | Path) -> bool:
    """Launch the downloaded Setup.exe (or open zip folder) detached from PrismTools."""
    p = Path(installer_path)
    if not p.is_file():
        return False
    try:
        if p.suffix.lower() == ".exe":
            subprocess.Popen([str(p)], close_fds=True, creationflags=get_subprocess_flags())
        else:
            os.startfile(str(p.parent))  # type: ignore[attr-defined]
        return True
    except Exception:
        return False
