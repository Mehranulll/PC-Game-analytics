"""Single-instance Windows mutex and background TrackerWorker QThread lifecycle manager."""

from __future__ import annotations

import ctypes
import logging
import sys

from PySide6.QtCore import QObject, QThread, Signal

from core.report_generator import ReportGenerator
from core.session_manager import SessionManager
from core.tracker import TrackerWorker
from storage.data_manager import DataManager

logger = logging.getLogger(__name__)

ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "Global\\PCAnalytics_SingleInstance_Mutex"


class SingleInstanceLock:
    """Prevents duplicate PC Analytics instances using a Windows named mutex."""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self.name = name
        self._handle = None
        self.already_running = False

    def acquire(self) -> bool:
        if sys.platform != "win32":
            return True
        try:
            kernel32 = ctypes.windll.kernel32
            # Try user-session local namespace if Global\ is denied
            for candidate in (self.name, self.name.replace("Global\\", "Local\\")):
                handle = kernel32.CreateMutexW(None, False, candidate)
                if handle:
                    err = kernel32.GetLastError()
                    self._handle = handle
                    if err == ERROR_ALREADY_EXISTS:
                        self.already_running = True
                        return False
                    return True
        except Exception as exc:
            logger.warning("Single-instance mutex check failed: %s", exc)
        return True

    def release(self) -> None:
        if sys.platform == "win32" and self._handle:
            try:
                ctypes.windll.kernel32.CloseHandle(self._handle)
            except Exception:
                pass
            self._handle = None


class ServiceManager(QObject):
    """Owns the background QThread executing TrackerWorker and supports clean restarts."""

    snapshot_ready = Signal(dict)
    status_changed = Signal(str)
    report_generated = Signal(dict)
    error_occurred = Signal(str)

    def __init__(
        self,
        data_manager: DataManager,
        session_manager: SessionManager,
        report_generator: ReportGenerator,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self.session_manager = session_manager
        self.report_generator = report_generator
        self._thread: QThread | None = None
        self._worker: TrackerWorker | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    @property
    def is_paused(self) -> bool:
        return self._worker.is_paused if self._worker else True

    @property
    def running_apps_set(self) -> set[str]:
        return self._worker.running_apps_set if self._worker else set()

    def start(self) -> None:
        if self.is_running:
            return
        self._thread = QThread()
        self._worker = TrackerWorker(
            self.data_manager, self.session_manager, self.report_generator
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.snapshot_ready.connect(self.snapshot_ready)
        self._worker.status_changed.connect(self.status_changed)
        self._worker.report_generated.connect(self.report_generated)
        self._worker.error_occurred.connect(self.error_occurred)
        self._thread.start()
        logger.info("Tracking service started.")

    def stop(self, timeout_ms: int = 4000) -> None:
        if self._worker:
            self._worker.stop()
        if self._thread and self._thread.isRunning():
            self._thread.quit()
            if not self._thread.wait(timeout_ms):
                logger.warning("Tracking thread did not exit in %dms", timeout_ms)
        self._worker = None
        self._thread = None

    def restart(self) -> None:
        logger.info("Restarting tracking service...")
        was_paused = self.is_paused
        self.stop()
        self.data_manager.settings["tracking_enabled"] = not was_paused
        self.start()

    def pause(self) -> None:
        if self._worker:
            self._worker.pause()
        self.data_manager.settings["tracking_enabled"] = False
        self.data_manager.save_settings(self.data_manager.settings)

    def resume(self) -> None:
        if self._worker:
            self._worker.resume()
        self.data_manager.settings["tracking_enabled"] = True
        self.data_manager.save_settings(self.data_manager.settings)

    def apply_settings(self) -> None:
        if self._worker:
            self._worker.apply_settings()
