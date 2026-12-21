"""Extract release notes for APP_VERSION from CHANGELOG.md for GitHub Releases."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import APP_VERSION  # noqa: E402


def main() -> int:
    ver = sys.argv[1].lstrip("v").strip() if len(sys.argv) > 1 else APP_VERSION
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "build" / "release_notes.md"

    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^## \[{re.escape(ver)}\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog, re.M | re.S)
    notes = m.group(1).strip() if m else f"Release PrismTools v{ver}."

    footer = (
        "\n\n---\n"
        "### Установка / Installation\n"
        f"- Скачайте и запустите **`PrismTools-Setup-v{ver}.exe`** "
        "(права администратора не требуются; существующие настройки сохраняются при обновлении).\n"
        f"- Download and run **`PrismTools-Setup-v{ver}.exe`** "
        "(no administrator rights required; existing settings are preserved on upgrade).\n"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(notes + footer, encoding="utf-8")
    print(f"Wrote release notes for v{ver} -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
