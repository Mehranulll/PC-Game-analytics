"""Shared constants, categories, timestamp and formatting utilities."""

from __future__ import annotations

from datetime import datetime, date

CATEGORIES = [
    "Games",
    "Browsers",
    "Development",
    "Communication",
    "Productivity",
    "Media",
    "Utilities",
    "Other",
]

CATEGORY_COLORS = {
    "Games": "#F43F5E",
    "Browsers": "#3B82F6",
    "Development": "#8B5CF6",
    "Communication": "#10B981",
    "Productivity": "#F59E0B",
    "Media": "#EC4899",
    "Utilities": "#06B6D4",
    "Other": "#64748B",
}

PLATFORMS = [
    "Steam",
    "Epic Games",
    "Riot Games",
    "Xbox / Microsoft Store",
    "EA",
    "Ubisoft",
    "Battle.net",
    "Standalone",
    "Emulator",
    "Custom",
]


def now_local() -> datetime:
    """Return current timezone-aware local datetime."""
    return datetime.now().astimezone()


def today_str() -> str:
    return now_local().date().isoformat()


def tz_offset_str(dt: datetime | None = None) -> str:
    dt = dt or now_local()
    offset = dt.strftime("%z")  # e.g. +0600
    if len(offset) == 5:
        return f"{offset[:3]}:{offset[3:]}"
    return offset or "+00:00"


def parse_iso_date(value: str) -> date:
    return date.fromisoformat(value)


def format_duration(seconds: float, compact: bool = False) -> str:
    """Format seconds as human-readable duration (e.g. '2h 14m' or '14m 05s')."""
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        if compact:
            return f"{hours}h {minutes}m"
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        if compact:
            return f"{minutes}m"
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def format_hours(seconds: float) -> str:
    return f"{max(0.0, seconds) / 3600.0:.1f}h"
