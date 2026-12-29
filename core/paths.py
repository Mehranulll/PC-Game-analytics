"""Application path resolution (safe for both source runs and PyInstaller builds)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "PC-Analytics"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    """Directory containing bundled read-only resources (config defaults, assets)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def get_default_data_root() -> Path:
    """Writable root for user data & runtime config.

    When packaged with PyInstaller, stores data under %LOCALAPPDATA%\\PC-Analytics
    so it stays outside the executable directory.
    """
    if is_frozen():
        local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local_app_data) / APP_NAME
    return Path(__file__).resolve().parent.parent


def get_config_dir() -> Path:
    return get_default_data_root() / "config"


def get_bundled_config_dir() -> Path:
    return get_bundle_dir() / "config"


def get_assets_dir() -> Path:
    return get_bundle_dir() / "assets"


def ensure_data_subdirs(data_dir: Path) -> dict[str, Path]:
    paths = {
        "root": data_dir,
        "daily": data_dir / "daily",
        "applications": data_dir / "applications",
        "reports": data_dir / "reports",
    }
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    return paths
