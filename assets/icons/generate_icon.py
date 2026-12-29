"""Generate PC Analytics .png and .ico icon assets using PySide6 (zero extra dependencies)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.tray_manager import create_app_icon


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    out_dir = Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)
    icon = create_app_icon(256, status="none")
    pm = icon.pixmap(256, 256)
    png_path = out_dir / "pc_analytics.png"
    ico_path = out_dir / "pc_analytics.ico"
    pm.save(str(png_path), "PNG")
    pm.save(str(ico_path), "ICO")
    print(f"Generated {png_path} and {ico_path}")


if __name__ == "__main__":
    main()
