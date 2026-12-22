"""Prepare the notices distributed with both binaries and the source companion."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import APP_VERSION, get_subprocess_flags

SOURCES = json.loads((ROOT / "scripts/sources.json").read_text(encoding="utf8"))
ENGINES = {
    "ffmpeg.exe": "ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07",
    "ffprobe.exe": "df0199f606faa88e9ad192732a7c3987acfb647663534c297772e17730611a08",
    "yt-dlp.exe": "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6",
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked_sources(cache):
    cache.mkdir(exist_ok=True, parents=True)
    for name, spec in SOURCES.items():
        path = cache / name
        if path.is_file() and sha(path) == spec["sha256"]:
            continue
        url = spec["url"]
        urls = [url]
        if "mirrors.dotsrc.org/qtproject/" in url:
            urls.append(url.replace("mirrors.dotsrc.org/qtproject/", "download.qt.io/"))
        for link in urls:
            print(f"Fetching {link}", flush=True)
            result = subprocess.run(
                ["curl.exe", "-fsSL", "--retry", "2", "--connect-timeout", "12",
                 "--max-time", "240", "--output", str(path), link],
                creationflags=get_subprocess_flags(),
            )
            if not result.returncode and sha(path) == spec["sha256"]:
                break
        else:
            raise ValueError(f"Missing or mismatched source archive: {name}")


def qt_credits(cache, target):
    # Include upstream attribution and notices even for optional features of each module.
    files = {}
    for name in SOURCES:
        if not name.startswith(("qt", "pyside")) or not name.endswith(".tar.xz"):
            continue
        with tarfile.open(cache / name, "r:xz") as archive:
            for member in archive:
                path = PurePosixPath(member.name)
                if not member.isfile() or member.size > 2_000_000:
                    continue
                if ("LICENSES" in path.parts or path.name.startswith("qt_attribution")
                        or ("3rdparty" in path.parts and path.name.upper().startswith(
                            ("LICENSE", "COPYING", "NOTICE", "COPYRIGHT", "LICENCE")))):
                    content = archive.extractfile(member).read()
                    if b"\0" not in content:
                        files.setdefault(content, []).append(member.name)
    if not any("qtmultimedia" in p and "ffmpeg" in p for paths in files.values() for p in paths):
        raise ValueError("Qt Multimedia notices missing")
    with (target / "Qt-attributions.txt").open("wb") as dest:
        for content, paths in files.items():
            dest.write(("\n\n" + "\n".join(paths) + "\n\n").encode())
            dest.write(content)


def python_credits(dest):
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", dest / "Python.txt")
    packages = []
    for line in (ROOT / "scripts/release-constraints.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        name, version = line.split("==")
        package = metadata.distribution(name)
        if version != package.version:
            raise ValueError(f"Expected {line}, found {package.version}")
        notices = []
        for f in package.files or []:
            if ".dist-info/" not in str(f) or "LicenseRef-Qt-Commercial" in str(f):
                continue
            if "/licenses/" in str(f) or f.name.lower().startswith(("license", "copying", "notice")):
                target = dest / "python" / name / Path(*f.parts[1:])
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(package.locate_file(f), target)
                notices.append(target.relative_to(dest).as_posix())
        if not notices and name in {"PySide6_Essentials", "PySide6_Addons", "shiboken6"}:
            notices = ["LGPL-3.0-only.txt", "Qt-attributions.txt"]
        if not notices:
            raise ValueError(f"No license for {line}")
        packages.append({"name": name, "version": version,
                         "upstream": f"https://pypi.org/project/{name}/{version}/",
                         "notices": notices})
    (dest / "python-packages.json").write_text(json.dumps(packages, indent=2), encoding="utf8")


def prepare(cache, target):
    checked_sources(cache)
    dest = target / "licenses"
    shutil.copytree(ROOT / "licenses", dest, dirs_exist_ok=True)
    for name in ["LICENSE", "THIRD_PARTY_NOTICES.md"]:
        shutil.copyfile(ROOT / name, target / name)
    shutil.copyfile(ROOT / "scripts/sources.json", dest / "sources.json")
    shutil.copyfile(ROOT / "docs/assets/vendor/legato-ui/LICENSE.txt", dest / "Legato-UI.txt")
    for name in ["OFL.txt", "Onest-OFL.txt"]:
        shutil.copyfile(ROOT / "assets/fonts" / name, dest / name)
    python_credits(dest)
    qt_credits(cache, dest)


def archive_sources(cache, notices):
    archive = ROOT / "dist" / f"PrismTools-v{APP_VERSION}-sources.tar"
    archive.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(archive, "w") as tar:
        app = Path(tmp) / f"PrismTools-v{APP_VERSION}.tar.gz"
        subprocess.run(["git", "archive", "--format=tar.gz", "--output", str(app), "HEAD"],
                       cwd=ROOT, check=True, creationflags=get_subprocess_flags())
        tar.add(app, app.name)
        for name in SOURCES:
            if sha(cache / name) != SOURCES[name]["sha256"]:
                raise ValueError(name)
            tar.add(cache / name, "upstream/" + name)
        tar.add(notices, "notices")
    print(f"{archive.name} sha256={sha(archive)}")


def validate(app):
    for name, digest in ENGINES.items():
        if sha(app / "bin" / name) != digest:
            raise ValueError(f"{name}: unexpected binary, run scripts/fetch_engines.ps1 -Force")
    if any(app.rglob("*[Vv]irtual[Kk]eyboard*.dll")):
        raise ValueError("Unexpected Qt Virtual Keyboard plugin")
    av = ctypes.CDLL(str(next((app / "_internal/PySide6").glob("avutil-*.dll"))))
    av.av_version_info.restype = ctypes.c_char_p
    av.avutil_license.restype = ctypes.c_char_p
    if av.av_version_info() != b"9.0.2" or not av.avutil_license().startswith(b"LGPL"):
        raise ValueError("Refresh the Qt Multimedia source bundle")
    for filename in ("LICENSE", "THIRD_PARTY_NOTICES.md", "licenses/Qt-attributions.txt",
                     "licenses/python-packages.json", "licenses/yt-dlp-third-party.txt"):
        if not (app / filename).is_file():
            raise FileNotFoundError(filename)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=("prepare", "archive", "validate"))
    parser.add_argument("--cache", type=Path, default=ROOT / "build" / "source-cache")
    parser.add_argument("--notices", type=Path, default=ROOT / "build" / "notices")
    args = parser.parse_args()
    if args.step == "prepare":
        prepare(args.cache, args.notices)
    elif args.step == "archive":
        archive_sources(args.cache, args.notices)
    else:
        validate(ROOT / "dist" / "PrismTools")
