"""Entry point for PC Analytics — native offline Windows desktop usage tracker."""

from __future__ import annotations

import atexit
import logging
import sys
from pathlib import Path

# Ensure package imports work when invoked from any working directory
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QMessageBox

from core.application_manager import ApplicationManager
from core.game_detector import GameDetector
from core.report_generator import ReportGenerator
from core.session_manager import SessionManager
from services.service_manager import ServiceManager, SingleInstanceLock
from services.startup_manager import StartupManager
from services.tray_manager import TrayManager, create_app_icon
from storage.data_manager import DataManager
from storage.report_manager import ReportManager
from ui.main_window import MainWindow


def _configure_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "pc_analytics.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("PC Analytics")
    app.setOrganizationName("PC Analytics")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(create_app_icon(64, "none"))

    # Enforce single running instance
    instance_lock = SingleInstanceLock()
    if not instance_lock.acquire():
        QMessageBox.information(
            None,
            "PC Analytics",
            "PC Analytics is already running.\nCheck the Windows system tray to open the dashboard.",
        )
        return 0
    atexit.register(instance_lock.release)

    data_manager = DataManager()
    _configure_logging(data_manager.data_dir / "logs")

    game_detector = GameDetector(data_manager)
    app_manager = ApplicationManager(data_manager, game_detector)
    session_manager = SessionManager(data_manager, app_manager)
    report_manager = ReportManager(data_manager.dirs["reports"])
    report_generator = ReportGenerator(data_manager, report_manager)
    startup_manager = StartupManager()
    service_manager = ServiceManager(data_manager, session_manager, report_generator)
    tray_manager = TrayManager()

    # Check if any 30-day cycle completed while the app was closed
    report_generator.check_and_finalize_completed_cycles()

    window = MainWindow(
        data_manager=data_manager,
        app_manager=app_manager,
        game_detector=game_detector,
        session_manager=session_manager,
        report_manager=report_manager,
        report_generator=report_generator,
        service_manager=service_manager,
        startup_manager=startup_manager,
        tray_manager=tray_manager,
    )

    atexit.register(service_manager.stop)
    tray_manager.show()
    service_manager.start()

    start_minimized = "--minimized" in sys.argv or bool(data_manager.settings.get("start_minimized", False))
    if not start_minimized:
        window.show()

    exit_code = app.exec()
    service_manager.stop()
    instance_lock.release()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
