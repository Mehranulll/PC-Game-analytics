# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for the standalone PC Analytics Installer Wizard (PC-Analytics-Setup.exe)."""

from pathlib import Path

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "dist" / "PC-Analytics.exe"), "payload"),
    (str(ROOT / "config" / "settings.json"), "config"),
    (str(ROOT / "config" / "game_catalogue.json"), "config"),
    (str(ROOT / "assets" / "icons"), "assets/icons"),
]

hiddenimports = [
    "win32com.client",
    "winreg",
]

a = Analysis(
    [str(ROOT / "installer" / "setup_wizard.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pyqtgraph", "torch", "scipy"],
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
    name="PC-Analytics-Setup",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon_file) if icon_file.exists() else None,
)
