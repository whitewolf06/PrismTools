"""Render release metadata once on Pages, avoiding visitor API requests."""

import json
from pathlib import Path
import re
import sys

release = json.load(sys.stdin)
tag = release["tagName"]
if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
    raise ValueError(tag)
assets = {item["name"]: item["size"] for item in release["assets"]}
setup = assets["PrismTools-Setup.exe"]
archive = f"PrismTools-{tag}-win64.zip"
portable = assets[archive]

for page in (Path("docs/index.html"), Path("docs/en/index.html")):
    html = page.read_text(encoding="utf-8")
    html = re.sub(r'data-version>v[\d.]+', f'data-version>{tag}', html)
    html = re.sub(r'"softwareVersion": "[\d.]+"', f'"softwareVersion": "{tag[1:]}"', html)
    html = re.sub(r'data-zip href="[^"]+"',
                  f'data-zip href="https://github.com/whitewolf06/PrismTools/releases/download/{tag}/{archive}"',
                  html)
    for attribute, size in [("data-size", setup), ("data-zipsize", portable)]:
        html = re.sub(rf'{attribute}>\d+', f'{attribute}>{round(size / 1048576)}', html)
    page.write_text(html, encoding="utf-8")
