"""Background tracking worker running in a dedicated QThread so the UI never blocks."""

from __future__ import annotations

import logging
import threading
import time

from PySide6.QtCore import QObject, Signal

from core.foreground_monitor import ForegroundMonitor
from core.idle_monitor import IdleMonitor
from core.models import now_local
from core.process_monitor import ProcessMonitor
from core.report_generator import ReportGenerator
from core.session_manager import SessionManager
from storage.data_manager import DataManager

logger = logging.getLogger(__name__)


class TrackerWorker(QObject):
    """Polls running processes, active foreground app, and idle status in the background."""

    snapshot_ready = Signal(dict)   # live snapshot + running_exes + paused flag
    status_changed = Signal(str)    # 'active' | 'paused' | 'stopped'
    report_generated = Signal(dict) # emitted when a 30-day report is auto-finalized
    error_occurred = Signal(str)

    def __init__(
        self,
        data_manager: DataManager,
        session_manager: SessionManager,
        report_generator: ReportGenerator,
    ) -> None:
        super().__init__()
        self.data_manager = data_manager
        self.session_manager = session_manager
        self.report_generator = report_generator

        settings = data_manager.settings
        self.process_monitor = ProcessMonitor(
            ignore_system=bool(settings.get("ignore_system_processes", True)),
            ignored_exes=set(settings.get("ignored_exes", [])),
        )
        self.foreground_monitor = ForegroundMonitor()
        self.idle_monitor = IdleMonitor(
            idle_threshold_seconds=int(settings.get("idle_threshold_seconds", 300))
        )

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._paused = not bool(settings.get("tracking_enabled", True))
        self._last_mono: float | None = None
        self._last_flush_mono: float = time.monotonic()
        self._last_cycle_check_date: str = ""
        self._latest_running: set[str] = set()

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    @property
    def running_apps_set(self) -> set[str]:
        with self._lock:
            return set(self._latest_running)

    def apply_settings(self) -> None:
        with self._lock:
            s = self.data_manager.settings
            self.process_monitor.ignore_system = bool(s.get("ignore_system_processes", True))
            self.process_monitor.ignored_exes = {
                str(x).lower().strip() for x in s.get("ignored_exes", []) if str(x).strip()
            }
            self.idle_monitor.idle_threshold_seconds = max(10, int(s.get("idle_threshold_seconds", 300)))

    def pause(self) -> None:
        with self._lock:
            if not self._paused:
                self._paused = True
                self.session_manager.close_all_sessions(now_local())
                self.session_manager.flush(force=True)
                self._last_mono = None
        self.status_changed.emit("paused")

    def resume(self) -> None:
        with self._lock:
            if self._paused:
                self._paused = False
                self._last_mono = time.monotonic()
        self.status_changed.emit("active")

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        """Main loop executed inside QThread."""
        self._stop_event.clear()
        self._last_mono = time.monotonic()
        self._last_flush_mono = self._last_mono
        self.status_changed.emit("paused" if self._paused else "active")

        try:
            while not self._stop_event.is_set():
                poll_interval = max(1.0, float(self.data_manager.settings.get("poll_interval_seconds", 2.0)))
                flush_interval = max(10.0, float(self.data_manager.settings.get("flush_interval_seconds", 30.0)))
                max_gap = max(15.0, float(self.data_manager.settings.get("sleep_gap_threshold_seconds", 20.0)))

                today = now_local().date()
                if today.isoformat() != self._last_cycle_check_date:
                    self._last_cycle_check_date = today.isoformat()
                    try:
                        reports = self.report_generator.check_and_finalize_completed_cycles(today)
                        for rep in reports:
                            self.report_generated.emit(rep)
                    except Exception as exc:
                        logger.exception("Cycle finalization check failed: %s", exc)

                with self._lock:
                    paused = self._paused

                if paused:
                    self._last_mono = time.monotonic()
                    snap = self.session_manager.get_live_snapshot(is_idle=False)
                    snap["paused"] = True
                    snap["running_exes"] = list(self._latest_running)
                    self.snapshot_ready.emit(snap)
                    self._stop_event.wait(poll_interval)
                    continue

                try:
                    now_mono = time.monotonic()
                    delta = (now_mono - self._last_mono) if self._last_mono is not None else 0.0
                    self._last_mono = now_mono

                    running_apps = self.process_monitor.get_running_apps()
                    running_exes = {k: v.display_exe for k, v in running_apps.items()}
                    fg_exe, _ = self.foreground_monitor.get_foreground_exe()
                    if fg_exe and fg_exe not in running_exes:
                        from core.process_monitor import is_ignored_exe
                        if is_ignored_exe(
                            fg_exe,
                            self.process_monitor.ignore_system,
                            self.process_monitor.ignored_exes,
                        ):
                            fg_exe = None
                    is_idle, idle_secs = self.idle_monitor.is_idle()

                    with self._lock:
                        self._latest_running = set(running_exes.keys())
                        snap = self.session_manager.process_tick(
                            delta_seconds=delta,
                            running_exes=running_exes,
                            foreground_exe=fg_exe,
                            is_idle=is_idle,
                            timestamp=now_local(),
                            max_gap_seconds=max_gap,
                        )
                        if (now_mono - self._last_flush_mono) >= flush_interval:
                            self.session_manager.flush(force=False)
                            self._last_flush_mono = now_mono

                    snap["paused"] = False
                    snap["idle_current_seconds"] = idle_secs
                    if self.data_manager.settings.get("only_track_listed_apps", True):
                        snap["running_exes"] = [
                            exe for exe in running_exes.keys()
                            if self.session_manager.app_manager.get_info(exe).get("is_game")
                        ]
                    else:
                        snap["running_exes"] = list(running_exes.keys())
                    self.snapshot_ready.emit(snap)
                except Exception as exc:
                    logger.exception("Tracking tick error: %s", exc)
                    self.error_occurred.emit(str(exc))

                self._stop_event.wait(poll_interval)
        finally:
            with self._lock:
                self.session_manager.close_all_sessions(now_local())
                self.session_manager.flush(force=True)
            self.status_changed.emit("stopped")
