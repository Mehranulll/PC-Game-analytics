"""Session tracking with strictly separated running, foreground, idle, and gaming metrics."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from core.application_manager import ApplicationManager
from core.models import now_local, tz_offset_str
from storage.data_manager import DataManager, empty_daily_record

logger = logging.getLogger(__name__)


class SessionManager:
    """Accumulates daily usage and discrete sessions without fabricating gaps or duplicates.

    Metrics kept strictly separate:
    - tracking_seconds: total online/tracked time (excluding sleep/pause gaps)
    - foreground_seconds: active (non-idle) foreground window duration
    - gaming_seconds: time when a process from the tracked game list is running
    - idle_seconds: total online time minus gaming time (tracking_seconds - gaming_seconds)
    - input_idle_seconds: keyboard/mouse inactivity from Windows GetLastInputInfo
    - per-app running_seconds: time at least one process of the app existed
    - per-app foreground_seconds: time the app was active foreground while non-idle
    """

    def __init__(self, data_manager: DataManager, app_manager: ApplicationManager) -> None:
        self.data_manager = data_manager
        self.app_manager = app_manager
        self._current_date: str = now_local().date().isoformat()
        self._record: dict[str, Any] = self.data_manager.load_daily(
            self._current_date, create_if_missing=True
        ) or empty_daily_record(self._current_date)
        self._dirty = False

        # Active open sessions (never duplicated)
        self._active_fg: dict[str, Any] | None = None
        self._active_idle: dict[str, Any] | None = None
        self._active_games: dict[str, dict[str, Any]] = {}

    @property
    def current_date(self) -> str:
        return self._current_date

    @property
    def current_record(self) -> dict[str, Any]:
        return self._record

    @property
    def active_foreground(self) -> dict[str, Any] | None:
        return dict(self._active_fg) if self._active_fg else None

    @property
    def active_games(self) -> list[dict[str, Any]]:
        return [dict(g) for g in self._active_games.values()]

    def _check_day_rollover(self, ts: datetime) -> None:
        date_str = ts.date().isoformat()
        if date_str != self._current_date:
            # Close sessions at end of old day before rotating
            self.close_all_sessions(ts)
            self.flush(force=True)
            self._current_date = date_str
            self._record = self.data_manager.load_daily(
                date_str, create_if_missing=True
            ) or empty_daily_record(date_str)
            self._dirty = False

    def _ensure_daily_app(self, canonical_exe: str, info: dict[str, Any]) -> dict[str, Any]:
        apps = self._record.setdefault("apps", {})
        if canonical_exe not in apps:
            apps[canonical_exe] = {
                "running_seconds": 0.0,
                "foreground_seconds": 0.0,
                "display_name": info["display_name"],
                "category": info["category"],
                "is_game": info["is_game"],
            }
        else:
            apps[canonical_exe]["display_name"] = info["display_name"]
            apps[canonical_exe]["category"] = info["category"]
            apps[canonical_exe]["is_game"] = info["is_game"]
        return apps[canonical_exe]

    def process_tick(
        self,
        delta_seconds: float,
        running_exes: dict[str, str],
        foreground_exe: str | None,
        is_idle: bool,
        timestamp: datetime | None = None,
        max_gap_seconds: float = 20.0,
    ) -> dict[str, Any]:
        """Advance tracking state by one polling tick.

        running_exes: mapping lowercase_exe -> display_exe for currently running processes.
        Returns a lightweight live snapshot dictionary for the UI.
        """
        ts = timestamp or now_local()
        self._check_day_rollover(ts)

        # Sleep / resume / stall guard: never credit a huge gap as usage or idle
        if delta_seconds <= 0 or delta_seconds > max_gap_seconds:
            if delta_seconds > max_gap_seconds:
                logger.info("Detected sleep/resume gap of %.1fs; closing open sessions.", delta_seconds)
                self.close_all_sessions(ts)
            return self.get_live_snapshot(is_idle=is_idle, timestamp=ts)

        self._record["has_data"] = True
        self._record["timezone"] = tz_offset_str(ts)
        self._record["tracking_seconds"] = float(self._record.get("tracking_seconds", 0.0)) + delta_seconds

        # 1. Running duration per unique canonical app (multi-process apps already grouped)
        only_listed = bool(self.data_manager.settings.get("only_track_listed_apps", True))
        running_canonical: dict[str, dict[str, Any]] = {}
        for exe_key, raw_name in running_exes.items():
            canonical = self.app_manager.resolve_canonical(exe_key)
            if canonical not in running_canonical:
                info = self.app_manager.get_info(canonical)
                if only_listed and not info.get("is_game"):
                    continue
                info = self.app_manager.ensure_app(canonical, raw_name)
                running_canonical[canonical] = info
                entry = self._ensure_daily_app(canonical, info)
                entry["running_seconds"] = float(entry.get("running_seconds", 0.0)) + delta_seconds

        # 2. Idle vs Active Foreground duration & sessions
        fg_canonical: str | None = None
        fg_info: dict[str, Any] | None = None
        if foreground_exe:
            candidate = self.app_manager.resolve_canonical(foreground_exe)
            cand_info = running_canonical.get(candidate)
            if cand_info is None and not only_listed:
                cand_info = self.app_manager.ensure_app(candidate, foreground_exe)
            if cand_info is not None:
                fg_canonical = candidate
                fg_info = cand_info

        if is_idle:
            self._record["input_idle_seconds"] = float(self._record.get("input_idle_seconds", 0.0)) + delta_seconds
            self._close_fg_session(ts)
            if self._active_idle is None:
                self._active_idle = {
                    "type": "idle",
                    "start": ts.isoformat(),
                    "end": ts.isoformat(),
                    "duration": 0.0,
                }
            self._active_idle["end"] = ts.isoformat()
            self._active_idle["duration"] += delta_seconds
        else:
            self._close_idle_session(ts)
            if fg_canonical and fg_info:
                self._record["foreground_seconds"] = float(self._record.get("foreground_seconds", 0.0)) + delta_seconds
                entry = self._ensure_daily_app(fg_canonical, fg_info)
                entry["foreground_seconds"] = float(entry.get("foreground_seconds", 0.0)) + delta_seconds

                if self._active_fg is None or self._active_fg["exe"] != fg_canonical:
                    self._close_fg_session(ts)
                    self._active_fg = {
                        "type": "foreground",
                        "exe": fg_canonical,
                        "display_name": fg_info["display_name"],
                        "category": fg_info["category"],
                        "is_game": fg_info["is_game"],
                        "start": ts.isoformat(),
                        "end": ts.isoformat(),
                        "duration": 0.0,
                    }
                self._active_fg["display_name"] = fg_info["display_name"]
                self._active_fg["category"] = fg_info["category"]
                self._active_fg["is_game"] = fg_info["is_game"]
                self._active_fg["end"] = ts.isoformat()
                self._active_fg["duration"] += delta_seconds
            else:
                self._close_fg_session(ts)

        # 3. Game sessions (only executables in the tracked game list — launchers never match)
        running_games = {k: v for k, v in running_canonical.items() if v.get("is_game")}
        if running_games:
            self._record["gaming_seconds"] = float(self._record.get("gaming_seconds", 0.0)) + delta_seconds

        # Idle time = total online time minus gaming time
        self._record["idle_seconds"] = max(
            0.0,
            float(self._record.get("tracking_seconds", 0.0)) - float(self._record.get("gaming_seconds", 0.0)),
        )

        # Close games that exited
        for exe_key in list(self._active_games.keys()):
            if exe_key not in running_games:
                self._close_game_session(exe_key, ts)

        # Start or extend active games
        for exe_key, info in running_games.items():
            if exe_key not in self._active_games:
                self._active_games[exe_key] = {
                    "type": "game",
                    "exe": exe_key,
                    "display_name": info["display_name"],
                    "platform": info.get("platform") or "Standalone",
                    "start": ts.isoformat(),
                    "end": ts.isoformat(),
                    "duration": 0.0,
                    "foreground_seconds": 0.0,
                }
            sess = self._active_games[exe_key]
            sess["display_name"] = info["display_name"]
            sess["end"] = ts.isoformat()
            sess["duration"] += delta_seconds
            if not is_idle and fg_canonical == exe_key:
                sess["foreground_seconds"] += delta_seconds

        self._dirty = True
        return self.get_live_snapshot(is_idle=is_idle, timestamp=ts)

    def _close_fg_session(self, ts: datetime) -> None:
        if self._active_fg is None:
            return
        self._active_fg["end"] = ts.isoformat()
        if self._active_fg["duration"] >= 1.0:
            self._record.setdefault("sessions", []).append(self._active_fg)
        self._active_fg = None

    def _close_idle_session(self, ts: datetime) -> None:
        if self._active_idle is None:
            return
        self._active_idle["end"] = ts.isoformat()
        if self._active_idle["duration"] >= 1.0:
            self._record.setdefault("sessions", []).append(self._active_idle)
        self._active_idle = None

    def _close_game_session(self, exe_key: str, ts: datetime) -> None:
        sess = self._active_games.pop(exe_key, None)
        if sess is None:
            return
        sess["end"] = ts.isoformat()
        if sess["duration"] >= 1.0:
            self._record.setdefault("sessions", []).append(sess)

    def close_all_sessions(self, ts: datetime | None = None) -> None:
        ts = ts or now_local()
        self._close_fg_session(ts)
        self._close_idle_session(ts)
        for exe_key in list(self._active_games.keys()):
            self._close_game_session(exe_key, ts)
        self._dirty = True

    def flush(self, force: bool = False) -> None:
        """Persist daily JSON & application catalogue atomically."""
        if not self._dirty and not force:
            return
        # Write a snapshot that includes in-progress sessions without closing/duplicating them
        snapshot = dict(self._record)
        sessions = list(self._record.get("sessions", []))
        if self._active_fg and self._active_fg["duration"] >= 1.0:
            sessions.append(dict(self._active_fg))
        if self._active_idle and self._active_idle["duration"] >= 1.0:
            sessions.append(dict(self._active_idle))
        for g in self._active_games.values():
            if g["duration"] >= 1.0:
                sessions.append(dict(g))
        snapshot["sessions"] = sessions
        self.data_manager.save_daily(snapshot)
        self.app_manager.save()
        self._dirty = False

    def get_live_snapshot(self, is_idle: bool = False, timestamp: datetime | None = None) -> dict[str, Any]:
        ts = timestamp or now_local()
        return {
            "timestamp": ts.isoformat(),
            "date": self._current_date,
            "is_idle": is_idle,
            "tracking_seconds": float(self._record.get("tracking_seconds", 0.0)),
            "foreground_seconds": float(self._record.get("foreground_seconds", 0.0)),
            "idle_seconds": max(
                0.0,
                float(self._record.get("tracking_seconds", 0.0)) - float(self._record.get("gaming_seconds", 0.0)),
            ),
            "input_idle_seconds": float(self._record.get("input_idle_seconds", 0.0)),
            "gaming_seconds": float(self._record.get("gaming_seconds", 0.0)),
            "current_fg": dict(self._active_fg) if self._active_fg else None,
            "active_games": [dict(g) for g in self._active_games.values()],
        }

    def reload_today(self) -> None:
        """Reload current day's record (e.g., after data deletion or data dir change)."""
        self._current_date = now_local().date().isoformat()
        self._active_fg = None
        self._active_idle = None
        self._active_games = {}
        self._record = self.data_manager.load_daily(
            self._current_date, create_if_missing=True
        ) or empty_daily_record(self._current_date)
        self._dirty = False
