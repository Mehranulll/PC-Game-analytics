"""Permanent JSON storage and indexing for 30-day cycle reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from storage.json_manager import JsonManager


class ReportManager:
    """Manages saving, listing, loading, and exporting report_NNN.json files."""

    def __init__(self, reports_dir: Path) -> None:
        self.reports_dir = Path(reports_dir)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def _report_path(self, cycle_number: int) -> Path:
        return self.reports_dir / f"report_{cycle_number:03d}.json"

    def save_report(self, report: dict[str, Any]) -> Path:
        cycle_number = int(report["cycle_number"])
        path = self._report_path(cycle_number)
        JsonManager.write_atomic(path, report, backup=True)
        return path

    def load_report(self, cycle_number: int) -> dict[str, Any] | None:
        path = self._report_path(cycle_number)
        data, _ = JsonManager.read_safe(path, default=None, validator=lambda d: isinstance(d, dict))
        return data

    def list_reports(self) -> list[dict[str, Any]]:
        reports: list[dict[str, Any]] = []
        for p in sorted(self.reports_dir.glob("report_*.json")):
            if ".corrupt." in p.name or p.name.endswith(".bak"):
                continue
            data, _ = JsonManager.read_safe(p, default=None, validator=lambda d: isinstance(d, dict))
            if data is not None and "cycle_number" in data:
                reports.append(data)
        reports.sort(key=lambda r: int(r["cycle_number"]))
        return reports

    def get_latest_report(self) -> dict[str, Any] | None:
        reports = self.list_reports()
        return reports[-1] if reports else None

    def export_report(self, cycle_number: int, dest_path: Path) -> Path | None:
        report = self.load_report(cycle_number)
        if report is None:
            return None
        JsonManager.write_atomic(dest_path, report, backup=False)
        return dest_path
