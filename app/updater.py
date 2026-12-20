"""Lightweight GitHub Releases auto-updater for PrismTools (0% idle CPU, async QThread)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

from .config import APP_NAME, APP_VERSION


def parse_semver(version_str: str) -> tuple[int, int, int]:
    """Parse 'v1.2.3' or '1.2.3-beta' into (1, 2, 3)."""
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", (version_str or "").strip())
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    return parse_semver(latest) > parse_semver(current)


def normalize_github_repo(raw: str) -> str:
    """Normalize 'https://github.com/user/PrismTools' or 'user/PrismTools' -> 'user/PrismTools'."""
    text = (raw or "").strip().rstrip("/")
    if not text:
        return ""
    text = re.sub(r"^https?://(?:www\.)?github\.com/", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\.git$", "", text, flags=re.IGNORECASE)
    parts = [p for p in text.split("/") if p]
    if len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}"
    return ""


def _build_opener(proxy: str = "") -> urllib.request.OpenerDirector:
    handlers = []
    clean = (proxy or "").strip()
    if clean.startswith(("http://", "https://")):
        handlers.append(urllib.request.ProxyHandler({"http": clean, "https": clean}))
    return urllib.request.build_opener(*handlers)


class UpdateCheckWorker(QThread):
    """Query GitHub Releases API for the latest PrismTools release."""

    check_finished = Signal(bool, dict, str)  # ok, info_dict, error_message

    def __init__(self, repo: str, proxy: str = "", parent=None) -> None:
        super().__init__(parent)
        self.repo = normalize_github_repo(repo)
        self.proxy = proxy.strip()

    def run(self) -> None:
        if not self.repo:
            self.check_finished.emit(
                False,
                {},
                "Укажите репозиторий GitHub в формате owner/PrismTools (например: whitewolf/PrismTools).",
            )
            return

        url = f"https://api.github.com/repos/{self.repo}/releases/latest"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
        }
        try:
            opener = _build_opener(self.proxy)
            req = urllib.request.Request(url, headers=headers)
            with opener.open(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                self.check_finished.emit(
                    False,
                    {},
                    f"Релизы не найдены в репозитории {self.repo}. Опубликуйте первый Release на GitHub.",
                )
            elif exc.code == 403:
                self.check_finished.emit(
                    False,
                    {},
                    "Превышен лимит запросов GitHub API. Повторите проверку чуть позже.",
                )
            else:
                self.check_finished.emit(False, {}, f"GitHub вернул ошибку HTTP {exc.code}.")
            return
        except Exception as exc:
            self.check_finished.emit(False, {}, f"Не удалось подключиться к GitHub: {exc}")
            return

        tag = str(data.get("tag_name") or "").strip()
        latest_ver = tag.lstrip("vV") or tag
        html_url = str(data.get("html_url") or f"https://github.com/{self.repo}/releases").strip()
        notes = str(data.get("body") or "").strip()
        assets = data.get("assets") if isinstance(data.get("assets"), list) else []

        # Pick best Windows installer asset: Setup.exe -> any .exe -> .zip
        chosen_asset: Optional[dict] = None
        for predicate in (
            lambda n: n.endswith(".exe") and ("setup" in n or "install" in n),
            lambda n: n.endswith(".exe"),
            lambda n: n.endswith(".zip"),
        ):
            for a in assets:
                name = str(a.get("name") or "").lower()
                if predicate(name) and a.get("browser_download_url"):
                    chosen_asset = a
                    break
            if chosen_asset is not None:
                break

        info = {
            "has_update": is_newer_version(latest_ver, APP_VERSION),
            "current_version": APP_VERSION,
            "latest_version": latest_ver,
            "tag": tag,
            "html_url": html_url,
            "notes": notes,
            "asset_name": str(chosen_asset.get("name") or "") if chosen_asset else "",
            "asset_url": str(chosen_asset.get("browser_download_url") or "") if chosen_asset else "",
            "asset_size": int(chosen_asset.get("size") or 0) if chosen_asset else 0,
        }
        self.check_finished.emit(True, info, "")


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
            subprocess.Popen([str(p)], close_fds=True)
        else:
            os.startfile(str(p.parent))  # type: ignore[attr-defined]
        return True
    except Exception:
        return False
