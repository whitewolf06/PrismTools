"""GitHub release discovery shared by the desktop updater and online setup."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path

from .config import APP_NAME, APP_VERSION, DEFAULT_UPDATE_REPO, safe_is_file

_REPO = re.compile(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+")
_TAG = re.compile(r"[vV]?\d{1,9}\.\d{1,9}\.\d{1,9}")
_USER_AGENT = f"{APP_NAME}/{APP_VERSION}"


def normalize_github_repo(raw: str) -> str:
    text = re.sub(r"^https?://(?:www\.)?github\.com/", "", (raw or "").strip(), flags=re.I)
    repo = re.sub(r"\.git$", "", "/".join(text.split("/")[:2]), flags=re.I)
    return repo if _REPO.fullmatch(repo) and repo.split("/")[1] not in (".", "..") else ""


def release_page(repo: str) -> str:
    return f"https://github.com/{repo}/releases/latest" if normalize_github_repo(repo) == repo and repo else ""


def _retry_at(exc: urllib.error.HTTPError, now: float) -> int:
    """Only attribute a 403 to throttling when GitHub supplies evidence."""
    headers = {k.lower(): str(v) for k, v in (exc.headers or {}).items()}
    if exc.code not in (403, 429):
        return 0
    retry = headers.get("retry-after", "")
    remaining = headers.get("x-ratelimit-remaining")
    try:
        message = str(json.loads(exc.read(8192)).get("message", "")).lower()
    except (AttributeError, ValueError, OSError, HTTPException):
        message = ""
    if exc.code == 403 and remaining != "0" and not retry and "rate limit" not in message:
        return 0
    deadlines = []
    if retry:
        try:
            deadlines.append(now + int(retry) if retry.isdecimal() else parsedate_to_datetime(retry).timestamp())
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    reset = headers.get("x-ratelimit-reset", "")
    if remaining == "0" and reset.isdecimal() and len(reset) <= 12:
        deadlines.append(int(reset))
    return math.ceil(max((t for t in deadlines if now < t <= now + 86400), default=now + 60))


def _api_release(opener, repo: str) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": _USER_AGENT},
    )
    with opener.open(req, timeout=8) as response:
        data = json.loads(response.read(2_000_000))
    if not isinstance(data, dict) or not _TAG.fullmatch(str(data.get("tag_name", ""))):
        raise ValueError("tag")
    return data


def _web_release(opener, repo: str) -> dict:
    # A genuine latest-release redirect is sufficient. Never execute a URL from HTML.
    req = urllib.request.Request(release_page(repo), headers={"User-Agent": _USER_AGENT})
    with opener.open(req, timeout=8) as response:
        url = response.geturl()
    prefix = f"https://github.com/{repo}/releases/tag/"
    tag = url[len(prefix):]
    if not url.lower().startswith(prefix.lower()) or not _TAG.fullmatch(tag):
        raise ValueError("redirect")
    return {"tag_name": tag, "web": True}


def _cache_path() -> Path:
    root = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".cache")
    return root / APP_NAME / "release-cache.json"


def _read_cache(path: Path, repo: str) -> dict:
    try:
        if safe_is_file(path) and path.stat().st_size <= 100_000:
            data = json.loads(path.read_bytes())
            if isinstance(data, dict) and data.get("repo") == repo:
                return data
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def _write_cache(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temp = Path(out.name)
            out.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
        try:
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    except OSError:
        pass  # A read-only profile shouldn't prevent an update.


def _release_info(repo: str, data: dict) -> dict:
    tag = data["tag_name"]
    version = tag.lstrip("vV")
    base = f"https://github.com/{repo}/releases"
    # Keep only our two known artifacts. The companion source bundle is never installable.
    result = {"tag": tag, "version": version, "html_url": f"{base}/tag/{tag}"}
    assets = data.get("assets")
    for key, name in (("setup", f"{APP_NAME}-Setup.exe"), ("portable", f"{APP_NAME}-v{version}-win64.zip")):
        if data.get("web") and repo.lower() == DEFAULT_UPDATE_REPO.lower():
            size = 0
        else:
            items = assets if isinstance(assets, list) else []
            asset = next((a for a in items if isinstance(a, dict) and a.get("name") == name), None)
            if not asset:
                continue
            size = asset.get("size", 0)
        result[key] = {"asset_name": name, "download_url": f"{base}/download/{tag}/{name}",
                       "size": size if isinstance(size, int) else 0}
    return result


def latest_release(repo: str, opener=None, *, automatic: bool = False, setup: bool = False) -> dict:
    repo = normalize_github_repo(repo)
    if not repo:
        raise RuntimeError("Укажите репозиторий GitHub в настройках обновлений.")
    opener = opener or urllib.request.build_opener()
    now = time.time()
    path = _cache_path()
    cache = _read_cache(path, repo)
    retry = cache.get("retry", 0)
    if not isinstance(retry, int) or not now < retry <= now + 86400:
        retry = 0
    checked = cache.get("checked")
    data = cache.get("release")
    ttl = 900 if automatic else 60
    if (not setup and isinstance(checked, int) and 0 <= now - checked < ttl
            and isinstance(data, dict) and _TAG.fullmatch(str(data.get("tag_name", "")))):
        return _release_info(repo, data)

    data = None
    status = 0
    if not retry:
        try:
            data = _api_release(opener, repo)
        except urllib.error.HTTPError as exc:
            with exc:
                status = exc.code
                retry = _retry_at(exc, now)
        except (OSError, ValueError, HTTPException, RecursionError):
            pass

    if data is None:
        try:
            data = _web_release(opener, repo)
        except (OSError, ValueError, HTTPException) as exc:
            if retry:
                _write_cache(path, {"repo": repo, "retry": retry})
                when = datetime.fromtimestamp(retry).strftime("%H:%M:%S")
                raise RuntimeError(f"GitHub ограничил запросы. Повторите проверку после {when} по местному времени.") from exc
            if status == 404:
                raise RuntimeError("Проверьте адрес репозитория. Публичный релиз не найден.") from exc
            if status:
                raise RuntimeError(f"GitHub вернул ошибку HTTP {status}.") from exc
            raise RuntimeError("Не удалось определить последний релиз на GitHub.") from exc

    result = _release_info(repo, data)
    # No credentials, user paths, arbitrary download URLs or release notes on disk.
    cached = {"tag_name": result["tag"], "assets": [
        {"name": result[key]["asset_name"], "size": result[key]["size"]}
        for key in ("setup", "portable") if key in result
    ]}
    _write_cache(path, {"repo": repo, "retry": retry, "checked": int(now), "release": cached})
    return result
