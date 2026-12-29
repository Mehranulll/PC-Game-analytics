"""Consecutive 30-day reporting cycle engine (never fabricates unavailable days)."""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from core.models import now_local
from storage.data_manager import DataManager
from storage.report_manager import ReportManager

logger = logging.getLogger(__name__)


def _pct_change(current: float, previous: float | None) -> float | None:
    if previous is None or previous <= 0:
        return None
    return round(((current - previous) / previous) * 100.0, 1)


class ReportGenerator:
    """Calculates and persists 30-day cycle reports and compares consecutive cycles."""

    def __init__(self, data_manager: DataManager, report_manager: ReportManager) -> None:
        self.data_manager = data_manager
        self.report_manager = report_manager

    def _cycle_length(self) -> int:
        return max(1, int(self.data_manager.settings.get("cycle_length_days", 30)))

    def get_cycle_status(self, today: date | None = None) -> dict[str, Any]:
        today = today or now_local().date()
        length = self._cycle_length()
        state = self.data_manager.load_cycle_state(today.isoformat())
        start = date.fromisoformat(state["cycle_start_date"])
        end = start + timedelta(days=length - 1)
        day_index = max(1, (today - start).days + 1)
        days_remaining = max(0, (end - today).days + 1)
        return {
            "cycle_number": int(state.get("cycle_number", 1)),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "cycle_length_days": length,
            "current_day": min(day_index, length),
            "days_remaining": days_remaining,
            "ready_to_finalize": today > end,
        }

    def check_and_finalize_completed_cycles(self, today: date | None = None) -> list[dict[str, Any]]:
        """Finalize any completed 30-day cycle(s) and advance to the next cycle."""
        today = today or now_local().date()
        length = self._cycle_length()
        state = self.data_manager.load_cycle_state(today.isoformat())
        generated: list[dict[str, Any]] = []

        while True:
            start = date.fromisoformat(state["cycle_start_date"])
            end = start + timedelta(days=length - 1)
            if today <= end:
                break

            cycle_num = int(state.get("cycle_number", 1))
            prev_report = self.report_manager.load_report(cycle_num - 1) if cycle_num > 1 else None
            report = self.build_report(
                cycle_number=cycle_num,
                start_date=start.isoformat(),
                end_date=end.isoformat(),
                previous_report=prev_report,
            )
            self.report_manager.save_report(report)
            generated.append(report)
            logger.info("Finalized 30-day report #%03d (%s to %s)", cycle_num, start, end)

            next_start = end + timedelta(days=1)
            state = {
                "schema_version": 1,
                "cycle_number": cycle_num + 1,
                "cycle_start_date": next_start.isoformat(),
                "last_completed_end_date": end.isoformat(),
            }
            self.data_manager.save_cycle_state(state)

        return generated

    def build_report(
        self,
        cycle_number: int,
        start_date: str,
        end_date: str,
        previous_report: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Compute full cycle report over [start_date, end_date], preserving unavailable days."""
        date_records = self.data_manager.load_date_range(start_date, end_date)
        total_days = len(date_records)
        days_with_data = 0
        days_unavailable = 0

        total_tracking = 0.0
        total_foreground = 0.0
        total_idle = 0.0
        total_gaming = 0.0

        app_totals: dict[str, dict[str, Any]] = {}
        game_totals: dict[str, dict[str, Any]] = {}
        category_totals: dict[str, float] = defaultdict(float)
        longest_sessions: list[dict[str, Any]] = []
        daily_breakdown: list[dict[str, Any]] = []

        for ds, rec in date_records.items():
            if rec is None or not rec.get("has_data", False):
                days_unavailable += 1
                daily_breakdown.append({
                    "date": ds,
                    "status": "unavailable",
                    "tracking_seconds": None,
                    "foreground_seconds": None,
                    "idle_seconds": None,
                    "gaming_seconds": None,
                })
                continue

            days_with_data += 1
            tr = float(rec.get("tracking_seconds", 0.0))
            fg = float(rec.get("foreground_seconds", 0.0))
            gm = float(rec.get("gaming_seconds", 0.0))
            idl = max(0.0, tr - gm)
            total_tracking += tr
            total_foreground += fg
            total_idle += idl
            total_gaming += gm

            daily_breakdown.append({
                "date": ds,
                "status": "tracked",
                "tracking_seconds": round(tr, 1),
                "foreground_seconds": round(fg, 1),
                "idle_seconds": round(idl, 1),
                "gaming_seconds": round(gm, 1),
            })

            for exe, adata in rec.get("apps", {}).items():
                app_fg = float(adata.get("foreground_seconds", 0.0))
                app_run = float(adata.get("running_seconds", 0.0))
                cat = adata.get("category", "Other")
                dname = adata.get("display_name", exe)
                is_game = bool(adata.get("is_game", False))

                if exe not in app_totals:
                    app_totals[exe] = {
                        "exe": exe,
                        "display_name": dname,
                        "category": cat,
                        "is_game": is_game,
                        "running_seconds": 0.0,
                        "foreground_seconds": 0.0,
                    }
                app_totals[exe]["running_seconds"] += app_run
                app_totals[exe]["foreground_seconds"] += app_fg
                app_totals[exe]["display_name"] = dname
                app_totals[exe]["category"] = cat
                category_totals[cat] += app_fg

            for sess in rec.get("sessions", []):
                stype = sess.get("type")
                dur = float(sess.get("duration", 0.0))
                if stype == "foreground" and dur > 0:
                    longest_sessions.append({
                        "exe": sess.get("exe"),
                        "display_name": sess.get("display_name", sess.get("exe")),
                        "category": sess.get("category", "Other"),
                        "date": ds,
                        "start": sess.get("start"),
                        "duration": round(dur, 1),
                    })
                elif stype == "game" and dur > 0:
                    gexe = sess.get("exe", "unknown")
                    if gexe not in game_totals:
                        game_totals[gexe] = {
                            "exe": gexe,
                            "display_name": sess.get("display_name", gexe),
                            "platform": sess.get("platform", "Standalone"),
                            "total_seconds": 0.0,
                            "foreground_seconds": 0.0,
                            "sessions": 0,
                            "longest_session": 0.0,
                        }
                    g = game_totals[gexe]
                    g["total_seconds"] += dur
                    g["foreground_seconds"] += float(sess.get("foreground_seconds", 0.0))
                    g["sessions"] += 1
                    if dur > g["longest_session"]:
                        g["longest_session"] = dur

        # Compute averages strictly over days_with_data (None if zero tracked days)
        avg_tracking = round(total_tracking / days_with_data, 1) if days_with_data > 0 else None
        avg_foreground = round(total_foreground / days_with_data, 1) if days_with_data > 0 else None
        avg_idle = round(total_idle / days_with_data, 1) if days_with_data > 0 else None
        avg_gaming = round(total_gaming / days_with_data, 1) if days_with_data > 0 else None

        most_used_apps = sorted(
            app_totals.values(), key=lambda x: x["foreground_seconds"], reverse=True
        )[:15]
        for a in most_used_apps:
            a["running_seconds"] = round(a["running_seconds"], 1)
            a["foreground_seconds"] = round(a["foreground_seconds"], 1)

        most_used_games = sorted(
            game_totals.values(), key=lambda x: x["total_seconds"], reverse=True
        )[:15]
        for g in most_used_games:
            g["total_seconds"] = round(g["total_seconds"], 1)
            g["foreground_seconds"] = round(g["foreground_seconds"], 1)
            g["longest_session"] = round(g["longest_session"], 1)
            g["average_session"] = round(g["total_seconds"] / g["sessions"], 1) if g["sessions"] else 0.0

        longest_sessions.sort(key=lambda x: x["duration"], reverse=True)
        longest_sessions = longest_sessions[:10]

        comparison = None
        if previous_report:
            comparison = {
                "previous_cycle_number": previous_report.get("cycle_number"),
                "tracking_change_pct": _pct_change(total_tracking, previous_report.get("total_tracking_seconds")),
                "foreground_change_pct": _pct_change(total_foreground, previous_report.get("total_foreground_seconds")),
                "idle_change_pct": _pct_change(total_idle, previous_report.get("total_idle_seconds")),
                "gaming_change_pct": _pct_change(total_gaming, previous_report.get("total_gaming_seconds")),
            }

        return {
            "schema_version": 1,
            "cycle_number": cycle_number,
            "start_date": start_date,
            "end_date": end_date,
            "generated_at": now_local().isoformat(),
            "total_days_in_cycle": total_days,
            "days_with_data": days_with_data,
            "days_unavailable": days_unavailable,
            "total_tracking_seconds": round(total_tracking, 1),
            "total_foreground_seconds": round(total_foreground, 1),
            "total_idle_seconds": round(total_idle, 1),
            "total_gaming_seconds": round(total_gaming, 1),
            "daily_averages": {
                "tracking_seconds": avg_tracking,
                "foreground_seconds": avg_foreground,
                "idle_seconds": avg_idle,
                "gaming_seconds": avg_gaming,
            },
            "most_used_apps": most_used_apps,
            "most_used_games": most_used_games,
            "longest_sessions": longest_sessions,
            "category_distribution": {k: round(v, 1) for k, v in sorted(category_totals.items(), key=lambda kv: kv[1], reverse=True)},
            "comparison_with_previous": comparison,
            "daily_breakdown": daily_breakdown,
        }
