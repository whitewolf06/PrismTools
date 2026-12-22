from pathlib import Path

root = Path(SPECPATH).parent
assets = root / "assets"
a = Analysis(
    [str(root / "installer/prismtools_setup.py")],
    pathex=[str(root)],
    datas=[(str(assets / "icon.ico"), "assets"), (str(assets / "icons/brand.png"), "assets/icons"),
           (str(assets / "fonts"), "assets/fonts"), (str(root / "build/notices"), ".")],
    excludes=["PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtNetwork",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtSql", "PySide6.QtSvg",
              "PySide6.QtPdf", "PySide6.QtOpenGL", "PySide6.QtWebEngineCore",
              "PySide6.QtWebEngineWidgets"],
)
a.binaries = [entry for entry in a.binaries if "virtualkeyboard" not in entry[0].lower()]
pyz = PYZ(a.pure)
setup = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="PrismTools-Setup",
            console=False, icon=str(assets / "icon.ico"))
