# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the one-file STS2Analyzer.exe.

Two things keep the binary from ballooning past 300 MB:

* The venv also carries Streamlit, Plotly and friends for the web dashboard.
  None of them are reachable from the desktop app, but PyInstaller's analysis
  finds them through pandas' optional plotting hooks unless told otherwise.
* PySide6 ships every Qt module. The desktop app needs Widgets, Gui, Core and
  Charts; WebEngine alone would add well over 100 MB.

Build with ``.\\build.ps1`` (or ``pyinstaller STS2Analyzer.spec --noconfirm``).
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)

# Qt Charts is imported lazily through PySide6's shiboken bindings, so the
# analysis does not always see it. Naming it explicitly avoids a working
# source run that crashes on launch once frozen.
hiddenimports = [
    "PySide6.QtCharts",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    *collect_submodules("sts2"),
]

excludes = [
    # Web dashboard stack -- used by web/streamlit_app.py, never by the desktop app.
    "streamlit",
    "plotly",
    "altair",
    "pydeck",
    "watchdog",
    "tornado",
    "uvicorn",
    "starlette",
    "fastapi",
    "git",
    "gitdb",
    # Plotting and science libraries pandas can optionally reach for.
    "matplotlib",
    "scipy",
    "IPython",
    "jupyter",
    "notebook",
    "sphinx",
    "pytest",
    "setuptools._distutils",
    # Qt modules the app does not touch. WebEngine is the expensive one.
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtWebSockets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQml",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtSerialPort",
    "PySide6.QtSensors",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtTest",
    "PySide6.QtSql",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtDataVisualization",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech",
    "PySide6.QtUiTools",
]

a = Analysis(
    # launcher.py, not src/sts2/__main__.py: PyInstaller runs its entry script
    # as __main__ with no package context, which breaks the relative imports
    # inside the package. The launcher imports sts2 as a package first.
    ["launcher.py"],
    pathex=["src"],
    binaries=[],
    datas=[("assets", "assets")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="STS2Analyzer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    # No console window: this is a GUI app, and a stray terminal behind the
    # window looks unfinished. The --cli path still works when launched from
    # an existing terminal.
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "icon.ico"),
)
