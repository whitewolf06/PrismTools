# PrismTools · third-party notices

Copyright © 2026 Dmitry Gorbach and PrismTools contributors.
The original PrismTools code (desktop, installer and MCP server) is released under
[GNU GPL version 3 only](LICENSE), SPDX `GPL-3.0-only`, without warranty.
Separate works retain their own terms. The GPL does not grant rights to service names,
trademarks, user files or media accessed through PrismTools.

## Source and rebuilding

Each Windows release starting with v0.20.3 provides the tagged PrismTools source,
the installer and portable ZIP, and a separate **PrismTools-vX.Y.Z-sources.tar** at
[GitHub Releases](https://github.com/whitewolf06/PrismTools/releases).
The TAR includes the project, upstream source archives under `upstream/`, and the same
notices as the binaries. See [sources and SHA-256](scripts/sources.json) and
[build versions](scripts/release-constraints.txt). Please report missing or
inaccessible source material [here](https://github.com/whitewolf06/PrismTools/issues).

On Windows x64 use Python 3.11, create a virtual environment in `.venv`, install
`-r requirements.txt -r scripts/release-constraints.txt` with pip and run
`scripts/fetch_engines.ps1` followed by `scripts/build_release.ps1` from the checked-out tag.
For offline source preparation copy the upstream archives into `build/source-cache`.
Qt libraries are separate DLLs. You can modify or replace compatible builds and
debug those changes. Rebuild the one-file installer with the modified wheels if needed.

## Windows distribution

- Python and its standard library are provided under the PSF license and the notices
  in `licenses/Python.txt`. The Microsoft C/C++ runtime DLLs retain Microsoft's terms.
  OpenSSL and libffi notices are included. The PyInstaller bootloader is covered by
  the GPL with its special exception. See its bundled COPYING file.
- PySide6, Shiboken and Qt 6.12.1 (The Qt Company and contributors) are used under
  LGPL-3.0 with applicable module and third-party terms. See
  [Qt licensing](https://doc.qt.io/qt-6/licenses-used-in-qt.html).
  `licenses/Qt-attributions.txt` contains the source modules' copyright and license
  notices, including notices for optional features. The Qt Multimedia backend uses
  **FFmpeg 9.0.2** under LGPL-2.1-or-later. The matching Qt build scripts are in
  the qt5 source archive under `coin/provisioning`.
- The separate **FFmpeg and FFprobe 9.1** programs are unmodified
  [Gyan essentials binaries](https://github.com/GyanD/codexffmpeg/releases/tag/9.1),
  GPL v3 or later. See [the build configuration and external libraries](licenses/FFmpeg-build.txt)
  and [upstream code](https://github.com/FFmpeg/FFmpeg/tree/74e4393595cf2b5857f0da925c4e0dd74ea306e5).
  The FFmpeg source tarball covers upstream FFmpeg. External codec libraries are
  separate projects, not part of that tarball.
- The separate [yt-dlp 2026.12.12 executable](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12)
  is distributed under GPL v3 or later. Its own code is under the Unlicense.
  See [bundled third-party licenses and source locations](licenses/yt-dlp-third-party.txt).
  Updating yt-dlp separately changes the installed version and may change its dependencies.
- The release inventory `licenses/python-packages.json` maps Python packages,
  including the MCP SDK (MIT) and certifi (MPL-2.0), to versions, PyPI source pages and
  their license files. It also includes build-only tools. The certifi source is included.
- Gavia and its Onest base are covered by the SIL Open Font License 1.1.
  See [Gavia](assets/fonts/OFL.txt) and [Onest](assets/fonts/Onest-OFL.txt).
  Third-party service logos identify their respective services and belong to their owners.

## Website

The site includes [Legato UI styles](docs/assets/vendor/legato-ui/LICENSE.txt)
under MIT, [Gavia](docs/assets/fonts/OFL.txt) and [Onest](docs/assets/fonts/Onest-OFL.txt)
under OFL 1.1, and [Lucide notices](licenses/Lucide.txt) for interface icons.
