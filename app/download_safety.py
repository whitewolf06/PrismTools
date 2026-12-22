"""Shared guardrails for the desktop downloader, link preview and local MCP."""

from __future__ import annotations

import re
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QDir, QLockFile

from .config import get_subprocess_flags, kill_process_tree

BUSY = "Уже идёт проверка ссылки или загрузка. Дождитесь её завершения."
RATE_LIMIT = "Сервис временно ограничил запросы (429). Загрузка остановлена. Попробуйте позже."
CHALLENGE = "Сервис запросил проверку (CAPTCHA). Загрузка остановлена. Откройте сервис в браузере."
ISOLATION = ("--ignore-config", "--no-plugin-dirs", "--no-cookies", "--no-cookies-from-browser")
# Stop the current item and the rest of the playlist on errors, including failed segments.
GUARDS = (*ISOLATION, "--abort-on-error", "--no-skip-unavailable-fragments",
          "--retries", "0", "--fragment-retries", "0", "--extractor-retries", "0",
          "--concurrent-fragments", "1")


@contextmanager
def download_slot():
    """Single non-blocking slot across the GUI and all agents in the user session."""
    lock = QLockFile(str(Path(QDir.tempPath()) / "PrismTools-media-download.lock"))
    lock.setStaleLockTime(0)  # A large video can take hours. Qt still detects dead processes.
    acquired = lock.tryLock(0)
    try:
        yield acquired
    finally:
        if acquired:
            lock.unlock()


def stop_reason(message: str) -> str:
    """Recognize explicit rate limits and bot challenges, not generic HTTP 403s."""
    low = message.lower().replace("’", "'")
    if re.search(r"\b(?:http(?:/\d(?:\.\d)?)?(?: error)?|status(?: code)?)[\s:=]+429\b", low) or "too many requests" in low:
        return RATE_LIMIT
    if any(part in low for part in ("captcha", "not a bot", "unusual traffic", "verify you are human",
                                    "verify you're human", "verify that you are human", "confirm you're human")):
        return CHALLENGE
    return ""


def run_guarded(cmd, *, timeout, on_start=None):
    """Monitor stderr while collecting stdout (JSON or path markers), including warnings."""
    proc = subprocess.Popen(
        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", creationflags=get_subprocess_flags(),
    )
    if on_start:
        on_start(proc)
    errors = []
    expired = threading.Event()

    def monitor():
        for line in proc.stderr:
            errors.append(line)
            if stop_reason(line):
                kill_process_tree(proc)
                break

    def expire():
        expired.set()
        kill_process_tree(proc)

    timer = threading.Timer(timeout, expire)
    reader = threading.Thread(target=monitor, daemon=True)
    timer.start()
    reader.start()
    try:
        stdout = proc.stdout.read()
        proc.wait()
        reader.join()
    finally:
        timer.cancel()
        proc.stdout.close()
        proc.stderr.close()
    if expired.is_set():
        raise subprocess.TimeoutExpired(cmd[0], timeout)
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, "".join(errors))
