# PyInstaller spec: one-file DOS2Builder.exe.
# Ships the app and data/game/*.json. Game icons and the font are NOT shipped: on first start the
# exe reads them from the player's own copy of the game (dos2builder/assets_setup.py).
# Build:  build.bat   (or: .venv\Scripts\pyinstaller DOS2Builder.spec --noconfirm)

import os

# the version of the code inside the exe: run_app.py runs an installed update only if it is newer
import re
os.makedirs("build", exist_ok=True)
with open("dos2builder/__init__.py", encoding="utf-8") as f:
    _version = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)
with open("build/version.txt", "w", encoding="utf-8") as f:
    f.write(_version)

datas = [
    ("build/version.txt", "."),
    ("data/game/*.json", "data/game"),
    ("build/app.png", "."),
    # the in-game mod (tools/build_mod.py), installed by the app's «Мод для игры» window
    ("dist/DOS2Builder_Bridge.pak", "mod"),
]
# Private build for a friend: set DOS2_BUNDLE_ASSETS=1 to put the game icons and font inside the exe.
# Do not publish such a build: the icons and the Quadraat font belong to Larian.
if os.environ.get("DOS2_BUNDLE_ASSETS") == "1":
    # PNGs go in as lossless WebP: same pixels, ~10 MB less (tools/webp_assets.py)
    import sys
    sys.path.insert(0, "tools")
    import webp_assets
    datas.append((webp_assets.build(), "assets"))
    # your own easter egg runner/music (data/easter is not in git): private builds only
    # only the files the app would pick (first runner, first music), not backups lying next to them
    for group in (("runner.webp", "runner.gif", "runner.png", "runner.jpg"), ("music.mp3", "music.wav")):
        pick = next((n for n in group if os.path.exists(os.path.join("data/easter", n))), None)
        if pick:
            datas.append((os.path.join("data/easter", pick), "easter"))

unused_qt = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtSql",   # QtNetwork stays: QLocalServer keeps a single running copy
    "PySide6.QtTest", "PySide6.QtOpenGL", "PySide6.QtSvg",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtSerialPort", "PySide6.QtDesigner",
]

a = Analysis(
    ["run_app.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=["zipfile", "hashlib", "shutil", "tempfile", "urllib.request", "urllib.error",
                   "concurrent.futures", "importlib.abc", "importlib.machinery", "csv", "difflib"],
    excludes=unused_qt + ["tkinter", "pytest", "unittest", "numpy"],
)
# Qt plugins and Pillow drag in libraries the app never touches: software OpenGL, Qt Quick/QML, Qt PDF, AVIF.
# ~20 MB of the exe, nothing the app shows.
UNUSED_BINARIES = ("opengl32sw.dll", "qt6quick", "qt6qml", "qt6pdf", "qpdf.dll", "qdirect2d.dll", "_avif.")
a.binaries = [b for b in a.binaries if not any(u in b[0].lower().replace("\\", "/").split("/")[-1]
                                               for u in UNUSED_BINARIES)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="DOS2Builder",
    icon="build/app.ico",
    console=False,
    upx=False,
)
