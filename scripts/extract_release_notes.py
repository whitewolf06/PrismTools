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
        "### GPL-3.0-only · Source code\n"
        f"- [PrismTools v{ver}](https://github.com/whitewolf06/PrismTools/tree/v{ver}) · "
        f"[License](https://github.com/whitewolf06/PrismTools/blob/v{ver}/LICENSE) · "
        f"[Third-party notices](https://github.com/whitewolf06/PrismTools/blob/v{ver}/THIRD_PARTY_NOTICES.md)\n"
        f"- [Исходники приложения и библиотек / Source bundle (.tar)](https://github.com/whitewolf06/PrismTools/releases/download/v{ver}/PrismTools-v{ver}-sources.tar)\n\n"
        "### Установка / Installation\n"
        "- **Онлайн-установщик (рекомендуется):** скачайте **`PrismTools-Setup.exe`** — лёгкий установщик, который всегда сам скачивает актуальную версию, сохраняет настройки `settings.json` при обновлении и не требует прав администратора.\n"
        f"- **Портативная версия (ZIP):** скачайте **`PrismTools-v{ver}-win64.zip`**, распакуйте в любую папку и запустите `PrismTools.exe`.\n\n"
        "- **Online Installer (recommended):** download **`PrismTools-Setup.exe`** — lightweight bootstrap installer that always fetches the latest release, preserves `settings.json` on upgrades, and requires no admin rights.\n"
        f"- **Portable Archive (ZIP):** download **`PrismTools-v{ver}-win64.zip`**, extract anywhere, and run `PrismTools.exe`.\n"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(notes + footer, encoding="utf-8")
    print(f"Wrote release notes for v{ver} -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
