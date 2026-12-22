"""In-app Changelog dialog reading single-source assets/changelog.json (with CHANGELOG.md fallback)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import APP_NAME, APP_VERSION, get_app_dir, get_assets_dir
from .styles import apply_windows_titlebar_theme, get_app_stylesheet, get_theme, make_card

_HEADER_RE = re.compile(r"^##\s+\[([^\]]+)\]\s*[—–-]\s*(\d{4}-\d{2}-\d{2})\s*$")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _load_changelog_entries() -> list[dict]:
    """Load structured changelog entries from assets/changelog.json, falling back to CHANGELOG.md."""
    json_path = get_assets_dir() / "changelog.json"
    if json_path.is_file():
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            rels = data.get("releases", [])
            if isinstance(rels, list) and rels:
                return rels
        except Exception:
            pass

    md_path = get_app_dir() / "CHANGELOG.md"
    if not md_path.is_file():
        return []

    releases: list[dict] = []
    cur: Optional[dict] = None
    for raw in md_path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _HEADER_RE.match(raw.strip())
        if m:
            if cur is not None:
                releases.append(cur)
            cur = {"version": m.group(1).strip(), "date": m.group(2).strip(), "items": []}
            continue
        if cur is None:
            continue
        s = raw.strip()
        if s.startswith("- "):
            indent = len(raw) - len(raw.lstrip(" "))
            txt = _LINK_RE.sub(r"\1", s[2:]).strip()
            cur["items"].append({"text": txt, "sub": indent >= 2})
    if cur is not None:
        releases.append(cur)
    return releases[:25]


def _format_inline_html(text: str) -> str:
    """Convert lightweight markdown bold/code into clean Qt RichText HTML."""
    esc = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


class ChangelogDialog(QDialog):
    """Themed modal displaying release history from single-source changelog.json."""

    def __init__(
        self,
        theme_name: str = "dark",
        accent_name: str = "mint",
        repo: str = "whitewolf06/PrismTools",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._theme_name = theme_name
        self._accent_name = accent_name
        self._repo = (repo or "whitewolf06/PrismTools").strip()
        self._titlebar_synced = False

        self.setWindowTitle(f"История изменений — {APP_NAME} v{APP_VERSION}")
        self.setMinimumSize(620, 480)
        self.resize(700, 560)
        self.setStyleSheet(get_app_stylesheet(self._theme_name, self._accent_name))
        self._build_ui()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._titlebar_synced:
            self._titlebar_synced = True
            apply_windows_titlebar_theme(
                self, get_theme(self._theme_name, self._accent_name)["is_dark"]
            )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel(f"История изменений {APP_NAME}")
        title.setObjectName("PageTitle")
        head.addWidget(title)
        head.addStretch()

        ver_badge = QLabel(f"v{APP_VERSION}")
        ver_badge.setObjectName("TagOk")
        head.addWidget(ver_badge)
        root.addLayout(head)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 6, 4)
        body.setSpacing(10)

        entries = _load_changelog_entries()
        if not entries:
            empty = QLabel("Файл истории изменений не найден.")
            empty.setObjectName("MutedLabel")
            body.addWidget(empty)
        else:
            for idx, rel in enumerate(entries):
                card = make_card()
                cl = QVBoxLayout(card)
                cl.setContentsMargins(14, 12, 14, 12)
                cl.setSpacing(6)

                rh = QHBoxLayout()
                rh.setSpacing(8)
                v_lbl = QLabel(f"v{rel.get('version', '')}")
                v_lbl.setObjectName("TagOk" if idx == 0 else "TagNeutral")
                rh.addWidget(v_lbl)

                d_lbl = QLabel(str(rel.get("date", "")))
                d_lbl.setObjectName("MutedLabel")
                rh.addWidget(d_lbl)
                rh.addStretch()
                cl.addLayout(rh)

                for item in rel.get("items", []):
                    is_sub = bool(item.get("sub", False)) if isinstance(item, dict) else False
                    raw_txt = item.get("text", "") if isinstance(item, dict) else str(item)
                    prefix = "◦  " if is_sub else "•  "
                    lbl = QLabel(f"{prefix}{_format_inline_html(raw_txt)}")
                    lbl.setTextFormat(Qt.TextFormat.RichText)
                    lbl.setWordWrap(True)
                    if is_sub:
                        lbl.setObjectName("MutedLabel")
                        lbl.setContentsMargins(14, 0, 0, 0)
                    cl.addWidget(lbl)

                body.addWidget(card)

        body.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, stretch=1)

        footer = QHBoxLayout()
        footer.setSpacing(8)

        gh_btn = QPushButton("Все релизы на GitHub")
        gh_btn.setObjectName("GhostButton")
        gh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        gh_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(f"https://github.com/{self._repo}/releases"))
        )
        footer.addWidget(gh_btn)
        footer.addStretch()

        close_btn = QPushButton("Закрыть")
        close_btn.setObjectName("PrimaryButton")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        root.addLayout(footer)
