"""High-level JSON persistence for settings, daily activity, applications, and cycle state."""

from __future__ import annotations

import logging
import shutil
import threading
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from core.models import now_local, tz_offset_str
from core.paths import ensure_data_subdirs, get_bundled_config_dir, get_config_dir, get_default_data_root
from storage.json_manager import JsonManager

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: dict[str, Any] = {
    "schema_version": 1,
    "tracking_enabled": True,
    "poll_interval_seconds": 2.0,
    "flush_interval_seconds": 30.0,
    "idle_threshold_seconds": 300,
    "sleep_gap_threshold_seconds": 20.0,
    "theme": "dark",
    "minimize_to_tray": True,
    "start_minimized": False,
    "launch_on_startup": False,
    "data_dir": "",
    "cycle_length_days": 30,
    "ignore_system_processes": True,
    "ignored_exes": [],
    "only_track_listed_apps": True,
}


def empty_daily_record(date_str: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "date": date_str,
        "timezone": tz_offset_str(now_local()),
        "has_data": True,
        "tracking_seconds": 0.0,
        "foreground_seconds": 0.0,
        "idle_seconds": 0.0,
        "input_idle_seconds": 0.0,
        "gaming_seconds": 0.0,
        "apps": {},
        "sessions": [],
    }


def _validate_dict(obj: Any) -> bool:
    return isinstance(obj, dict)


def _validate_daily(obj: Any) -> bool:
    return (
        isinstance(obj, dict)
        and "date" in obj
        and isinstance(obj.get("apps", {}), dict)
        and isinstance(obj.get("sessions", []), list)
    )


class DataManager:
    """Thread-safe manager for all JSON files used by PC Analytics."""

    def __init__(self, data_dir: Path | None = None, config_dir: Path | None = None) -> None:
        self._lock = threading.RLock()
        self.config_dir = Path(config_dir) if config_dir else get_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.config_dir / "settings.json"
        self.game_catalogue_path = self.config_dir / "game_catalogue.json"
        self._ensure_default_configs()

        self.settings = self.load_settings()
        if data_dir is not None:
            resolved_data = Path(data_dir)
        elif self.settings.get("data_dir"):
            resolved_data = Path(self.settings["data_dir"])
        else:
            resolved_data = get_default_data_root() / "data"

        self.set_data_dir(resolved_data, persist=False)

    def _ensure_default_configs(self) -> None:
        bundled = get_bundled_config_dir()
        for name in ("settings.json", "game_catalogue.json"):
            target = self.config_dir / name
            src = bundled / name
            if not src.exists() or src.resolve() == target.resolve():
                continue
            if not target.exists():
                try:
                    shutil.copy2(src, target)
                except OSError as exc:
                    logger.warning("Could not copy default config %s: %s", name, exc)
            elif name == "game_catalogue.json":
                # Auto-merge newly bundled games when bundled schema_version is newer
                b_data, _ = JsonManager.read_safe(src, default={}, validator=_validate_dict)
                u_data, _ = JsonManager.read_safe(target, default={}, validator=_validate_dict)
                if (
                    isinstance(b_data, dict)
                    and isinstance(u_data, dict)
                    and int(b_data.get("schema_version", 1)) > int(u_data.get("schema_version", 1))
                ):
                    u_games = u_data.setdefault("games", {})
                    for exe, meta in b_data.get("games", {}).items():
                        u_games.setdefault(exe, meta)
                    u_launchers = {x.lower().strip() for x in u_data.get("launchers", [])}
                    u_launchers.update(x.lower().strip() for x in b_data.get("launchers", []))
                    u_data["launchers"] = sorted(u_launchers)
                    u_data["schema_version"] = int(b_data["schema_version"])
                    JsonManager.write_atomic(target, u_data, backup=True)

    def set_data_dir(self, new_dir: Path, persist: bool = True) -> None:
        with self._lock:
            self.data_dir = Path(new_dir)
            self.dirs = ensure_data_subdirs(self.data_dir)
            self.apps_path = self.dirs["applications"] / "applications.json"
            self.cycle_state_path = self.dirs["root"] / "cycle_state.json"
            if persist:
                self.settings["data_dir"] = str(self.data_dir)
                self.save_settings(self.settings)

    # --- Settings ---
    def load_settings(self) -> dict[str, Any]:
        with self._lock:
            data, _ = JsonManager.read_safe(self.settings_path, default={}, validator=_validate_dict)
            merged = dict(DEFAULT_SETTINGS)
            if isinstance(data, dict):
                merged.update(data)
            return merged

    def save_settings(self, settings: dict[str, Any]) -> None:
        with self._lock:
            self.settings = dict(DEFAULT_SETTINGS)
            self.settings.update(settings)
            JsonManager.write_atomic(self.settings_path, self.settings, backup=True)

    # --- Game catalogue ---
    def load_game_catalogue(self) -> dict[str, Any]:
        with self._lock:
            data, _ = JsonManager.read_safe(
                self.game_catalogue_path,
                default={"schema_version": 1, "launchers": [], "games": {}},
                validator=_validate_dict,
            )
            if not isinstance(data, dict):
                data = {"schema_version": 1, "launchers": [], "games": {}}
            data.setdefault("launchers", [])
            data.setdefault("games", {})
            return data

    def save_game_catalogue(self, catalogue: dict[str, Any]) -> None:
        with self._lock:
            JsonManager.write_atomic(self.game_catalogue_path, catalogue, backup=True)

    # --- Applications catalogue ---
    def load_applications(self) -> dict[str, Any]:
        with self._lock:
            data, _ = JsonManager.read_safe(
                self.apps_path,
                default={"schema_version": 1, "apps": {}},
                validator=_validate_dict,
            )
            if not isinstance(data, dict) or not isinstance(data.get("apps"), dict):
                return {"schema_version": 1, "apps": {}}
            return data

    def save_applications(self, apps_data: dict[str, Any]) -> None:
        with self._lock:
            JsonManager.write_atomic(self.apps_path, apps_data, backup=True)

    # --- Daily activity ---
    def daily_path(self, date_str: str) -> Path:
        return self.dirs["daily"] / f"{date_str}.json"

    def load_daily(self, date_str: str, create_if_missing: bool = False) -> dict[str, Any] | None:
        with self._lock:
            path = self.daily_path(date_str)
            if not path.exists() and not create_if_missing:
                return None
            data, recovered = JsonManager.read_safe(
                path,
                default=empty_daily_record(date_str) if create_if_missing else None,
                validator=_validate_daily,
            )
            if recovered and data is not None:
                JsonManager.write_atomic(path, data, backup=False)
            return data

    def save_daily(self, record: dict[str, Any]) -> None:
        with self._lock:
            date_str = record["date"]
            JsonManager.write_atomic(self.daily_path(date_str), record, backup=True)

    def list_daily_dates(self) -> list[str]:
        with self._lock:
            dates: list[str] = []
            for p in self.dirs["daily"].glob("*.json"):
                if ".corrupt." in p.name or p.name.endswith(".bak"):
                    continue
                try:
                    date.fromisoformat(p.stem)
                    dates.append(p.stem)
                except ValueError:
                    continue
            return sorted(dates)

    def load_date_range(self, start_date: str, end_date: str) -> dict[str, dict[str, Any] | None]:
        """Return mapping date_str -> record (or None if unavailable — never fabricated)."""
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        result: dict[str, dict[str, Any] | None] = {}
        cur = start
        while cur <= end:
            ds = cur.isoformat()
            result[ds] = self.load_daily(ds, create_if_missing=False)
            cur += timedelta(days=1)
        return result

    # --- Cycle state ---
    def load_cycle_state(self, default_start: str) -> dict[str, Any]:
        with self._lock:
            default = {
                "schema_version": 1,
                "cycle_number": 1,
                "cycle_start_date": default_start,
                "last_completed_end_date": None,
            }
            data, _ = JsonManager.read_safe(self.cycle_state_path, default=default, validator=_validate_dict)
            if not isinstance(data, dict) or "cycle_start_date" not in data:
                return default
            return data

    def save_cycle_state(self, state: dict[str, Any]) -> None:
        with self._lock:
            JsonManager.write_atomic(self.cycle_state_path, state, backup=True)

    # --- Export & Delete ---
    def export_all_data(self, dest_path: Path) -> Path:
        """Export settings, applications, daily files, and reports into one JSON bundle."""
        with self._lock:
            daily_records = {}
            for ds in self.list_daily_dates():
                rec = self.load_daily(ds)
                if rec is not None:
                    daily_records[ds] = rec
            reports = []
            for p in sorted(self.dirs["reports"].glob("report_*.json")):
                if ".corrupt." in p.name:
                    continue
                rep, _ = JsonManager.read_safe(p, default=None, validator=_validate_dict)
                if rep is not None:
                    reports.append(rep)
            bundle = {
                "schema_version": 1,
                "exported_at": now_local().isoformat(),
                "settings": self.settings,
                "applications": self.load_applications(),
                "cycle_state": self.load_cycle_state(now_local().date().isoformat()),
                "daily": daily_records,
                "reports": reports,
            }
            JsonManager.write_atomic(dest_path, bundle, backup=False)
            return dest_path

    def delete_all_data(self) -> None:
        """Remove all stored activity, applications, reports, and cycle state."""
        with self._lock:
            for key in ("daily", "applications", "reports"):
                folder = self.dirs[key]
                for p in folder.iterdir():
                    try:
                        if p.is_file():
                            p.unlink()
                        elif p.is_dir():
                            shutil.rmtree(p)
                    except OSError as exc:
                        logger.warning("Failed deleting %s: %s", p, exc)
            if self.cycle_state_path.exists():
                try:
                    self.cycle_state_path.unlink()
                except OSError as exc:
                    logger.warning("Failed deleting cycle state: %s", exc)
