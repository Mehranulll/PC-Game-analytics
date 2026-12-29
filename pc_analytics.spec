# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build specification for PC Analytics (Windows standalone desktop app)."""

from pathlib import Path

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "config" / "settings.json"), "config"),
    (str(ROOT / "config" / "game_catalogue.json"), "config"),
    (str(ROOT / "assets" / "icons"), "assets/icons"),
]

hiddenimports = [
    "pyqtgraph",
    "numpy",
    "psutil",
    "winreg",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "PySide6.QtWebEngine", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineCore", "PySide6.QtPdf", "PySide6.QtQml", "PySide6.QtQuick", "torch", "scipy"],
    noarchive=False,
)

pyz = PYZ(a.pure)

icon_file = ROOT / "assets" / "icons" / "pc_analytics.ico"

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PC-Analytics",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon_file) if icon_file.exists() else None,
)
