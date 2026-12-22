"""Single-source-of-truth metadata & changelog synchronizer for PrismTools.

Reads APP_VERSION from app/config.py and release entries from CHANGELOG.md, then updates:
  1. assets/changelog.json        (bundled for the desktop app's Changelog dialog)
  2. docs/assets/changelog.json   (served on prismtools.gorbach-dev.ru for the web Changelog modal)
  3. README.md                    (version badge & heading)
  4. docs/index.html & docs/en/index.html (JSON-LD softwareVersion)

Usage:
    .\.venv\Scripts\python.exe scripts/sync_meta.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import APP_VERSION  # noqa: E402

HEADER_RE = re.compile(r"^##\s+\[([^\]]+)\]\s*[—–-]\s*(\d{4}-\d{2}-\d{2})\s*$")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _clean_md_inline(text: str) -> str:
    """Strip markdown links while keeping readable text, bold markers cleaned lightly."""
    text = MD_LINK_RE.sub(r"\1", text)
    return text.strip()


def parse_changelog(md_path: Path, max_releases: int = 25) -> list[dict]:
    releases: list[dict] = []
    current: dict | None = None

    for raw_line in md_path.read_text(encoding="utf-8").splitlines():
        m = HEADER_RE.match(raw_line.strip())
        if m:
            if current is not None:
                releases.append(current)
            current = {
                "version": m.group(1).strip(),
                "date": m.group(2).strip(),
                "items": [],
            }
            continue

        if current is None:
            continue

        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("- "):
            indent = len(raw_line) - len(raw_line.lstrip(" "))
            item_text = _clean_md_inline(stripped[2:])
            current["items"].append({"text": item_text, "sub": indent >= 2})

    if current is not None:
        releases.append(current)

    return releases[:max_releases]


def sync_all() -> None:
    changelog_md = ROOT / "CHANGELOG.md"
    releases = parse_changelog(changelog_md)
    payload = {
        "current_version": APP_VERSION,
        "releases": releases,
    }
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"

    for out_path in (ROOT / "assets" / "changelog.json", ROOT / "docs" / "assets" / "changelog.json"):
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(encoded, encoding="utf-8")

    # Sync README.md badge & version markers if present
    readme_path = ROOT / "README.md"
    if readme_path.is_file():
        readme = readme_path.read_text(encoding="utf-8")
        new_readme = re.sub(
            r"(badge/version-v)[0-9]+\.[0-9]+\.[0-9]+(-)",
            rf"\g<1>{APP_VERSION}\g<2>",
            readme,
        )
        new_readme = re.sub(
            r"^(#\s+PrismTools\s+v)[0-9]+\.[0-9]+\.[0-9]+",
            rf"\g<1>{APP_VERSION}",
            new_readme,
            flags=re.M,
        )
        if new_readme != readme:
            readme_path.write_text(new_readme, encoding="utf-8")

    # Sync JSON-LD softwareVersion in landing pages (keep fallback display tag synced too? No, display tag tracks latest published binary release)
    for html_path in (ROOT / "docs" / "index.html", ROOT / "docs" / "en" / "index.html"):
        if html_path.is_file():
            txt = html_path.read_text(encoding="utf-8")
            updated = re.sub(
                r'("softwareVersion"\s*:\s*")([0-9]+\.[0-9]+\.[0-9]+)(")',
                rf'\g<1>{APP_VERSION}\g<3>',
                txt,
            )
            if updated != txt:
                html_path.write_text(updated, encoding="utf-8")

    print(f"Synced PrismTools v{APP_VERSION}: {len(releases)} releases -> assets/changelog.json & docs/assets/changelog.json")


if __name__ == "__main__":
    sync_all()
