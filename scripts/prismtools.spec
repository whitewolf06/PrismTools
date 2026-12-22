# Both executables share Python, Qt, SDK dependencies and the same app directory.
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

root = Path(SPECPATH).parent
a = Analysis(
    [str(root / "main.py"), str(root / "prism_mcp.py")],
    pathex=[str(root)],
    datas=copy_metadata("mcp") + collect_data_files("jsonschema_specifications") + [
        (str(root / "assets" / "skills" / "prismtools"), "assets/skills/prismtools"),
    ],
    excludes=["PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtSql", "PySide6.QtPdf",
              "PySide6.QtOpenGL", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"],
)
# The app uses native Windows text input, not Qt's QML virtual keyboard.
a.binaries = [entry for entry in a.binaries if "virtualkeyboard" not in entry[0].lower()]
pyz = PYZ(a.pure)


def executable(entry, name, console):
    # Keep all PyInstaller runtime hooks and only the selected entry point.
    scripts = [s for s in a.scripts if s[0] not in {"main", "prism_mcp"} or s[0] == entry]
    assert scripts[-1][0] == entry
    return EXE(pyz, scripts, [], exclude_binaries=True, name=name,
               console=console, icon=str(root / "assets" / "icon.ico"))


desktop = executable("main", "PrismTools", False)
server = executable("prism_mcp", "PrismTools-MCP", True)
bundle = COLLECT(desktop, server, a.binaries, a.datas, name="PrismTools")
