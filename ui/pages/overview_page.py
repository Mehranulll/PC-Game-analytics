"""Overview dashboard page: today's live metrics, top apps/games, timeline, and 7-day chart."""

from __future__ import annotations

from datetime import timedelta

from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.models import CATEGORY_COLORS, format_duration, now_local
from core.process_monitor import is_ignored_exe
from core.report_generator import ReportGenerator
from core.session_manager import SessionManager
from storage.data_manager import DataManager
from ui.components.cards import LiveStatusBanner, SectionCard, StatCard
from ui.components.charts import BarChartWidget, HorizontalBarsWidget, TimelineBarWidget


class OverviewPage(QWidget):
    """Main landing dashboard displaying today's real-time activity and 7-day snapshot."""

    def __init__(
        self,
        data_manager: DataManager,
        session_manager: SessionManager,
        report_generator: ReportGenerator,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self.session_manager = session_manager
        self.report_generator = report_generator
        self._theme = "dark"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(28, 24, 28, 28)
        root.setSpacing(18)
        scroll.setWidget(container)

        # Page header
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Overview")
        title.setObjectName("PageTitle")
        self._subtitle = QLabel("Today's activity summary")
        self._subtitle.setObjectName("PageSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(self._subtitle)
        header.addLayout(title_col)
        header.addStretch()

        self._cycle_label = QLabel("")
        self._cycle_label.setObjectName("MutedText")
        header.addWidget(self._cycle_label)
        root.addLayout(header)

        # Live status banner
        self.live_banner = LiveStatusBanner()
        root.addWidget(self.live_banner)

        # 4 KPI stat cards (metrics kept strictly separate!)
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(14)
        self.card_total = StatCard("Tracked PC Time", "0s", "Total online tracked time", "#5B7CFA")
        self.card_fg = StatCard("Foreground Time", "0s", "Active window (non-idle)", "#22C55E")
        self.card_idle = StatCard("Idle Time", "0s", "Total online − gaming time", "#F59E0B")
        self.card_gaming = StatCard("Gaming Time", "0s", "Tracked game exes running", "#F43F5E")
        kpi_grid.addWidget(self.card_total, 0, 0)
        kpi_grid.addWidget(self.card_fg, 0, 1)
        kpi_grid.addWidget(self.card_idle, 0, 2)
        kpi_grid.addWidget(self.card_gaming, 0, 3)
        root.addLayout(kpi_grid)

        # Today's 24h timeline card
        tl_card = SectionCard("Today's Activity Timeline", "Foreground (top), games (bottom strip), idle (amber)")
        self.timeline_bar = TimelineBarWidget(height=42)
        tl_card.body_layout.addWidget(self.timeline_bar)
        root.addWidget(tl_card)

        # Middle row: 7-day usage chart + top apps
        mid = QHBoxLayout()
        mid.setSpacing(14)

        chart_card = SectionCard("Last 7 Days — Foreground Usage", "Hours per day (missing days remain blank)")
        self.week_chart = BarChartWidget(height=210, y_label="Hours")
        chart_card.body_layout.addWidget(self.week_chart)
        mid.addWidget(chart_card, 3)

        top_apps_card = SectionCard("Most-Used Applications", "Today's foreground time")
        self.top_apps_bars = HorizontalBarsWidget()
        top_apps_card.body_layout.addWidget(self.top_apps_bars)
        mid.addWidget(top_apps_card, 2)
        root.addLayout(mid)

        # Bottom row: top games + categories
        bot = QHBoxLayout()
        bot.setSpacing(14)

        top_games_card = SectionCard("Most-Used Games", "Today's gaming time")
        self.top_games_bars = HorizontalBarsWidget()
        top_games_card.body_layout.addWidget(self.top_games_bars)
        bot.addWidget(top_games_card, 1)

        cat_card = SectionCard("Category Breakdown", "Today's foreground distribution")
        self.cat_bars = HorizontalBarsWidget()
        cat_card.body_layout.addWidget(self.cat_bars)
        bot.addWidget(cat_card, 1)
        root.addLayout(bot)

        root.addStretch()

    def apply_theme(self, theme: str) -> None:
        self._theme = theme
        self.week_chart.apply_theme(theme, "#5B7CFA" if theme == "dark" else "#3B5BDB")
        self.timeline_bar.apply_theme(theme)

    def update_live(self, snap: dict) -> None:
        paused = snap.get("paused", False)
        is_idle = snap.get("is_idle", False)
        fg = snap.get("current_fg")
        games = snap.get("active_games") or []

        if paused:
            state_text, dot_color = "Tracking Paused", "#F59E0B"
            fg_text, sess_text = "Foreground: paused", "Current session: —"
        elif is_idle:
            idle_now = snap.get("idle_current_seconds", 0.0)
            state_text, dot_color = "User Idle", "#F59E0B"
            fg_text = f"Inactive for {format_duration(idle_now)}"
            sess_text = "Active timer paused"
        else:
            state_text, dot_color = "Tracking Active", "#22C55E"
            if fg:
                fg_text = f"Foreground: {fg.get('display_name', fg.get('exe', '—'))}"
                sess_text = f"Current session: {format_duration(fg.get('duration', 0.0))}"
            else:
                fg_text = "Foreground: Desktop / None"
                sess_text = "Current session: —"

        game_text = ""
        if games:
            g = games[0]
            game_text = f"Playing: {g.get('display_name')} ({format_duration(g.get('duration', 0.0))})"

        self.live_banner.update_state(state_text, dot_color, fg_text, sess_text, game_text)

        self.card_total.set_value(format_duration(snap.get("tracking_seconds", 0.0)))
        self.card_fg.set_value(format_duration(snap.get("foreground_seconds", 0.0)))
        self.card_idle.set_value(format_duration(snap.get("idle_seconds", 0.0)))
        self.card_gaming.set_value(format_duration(snap.get("gaming_seconds", 0.0)))

    def refresh(self) -> None:
        today = now_local().date()
        self._subtitle.setText(today.strftime("%A, %B %d, %Y"))

        cycle = self.report_generator.get_cycle_status(today)
        self._cycle_label.setText(
            f"Cycle #{cycle['cycle_number']:03d} • Day {cycle['current_day']} of {cycle['cycle_length_days']}"
        )

        rec = self.session_manager.current_record
        tr_s = float(rec.get("tracking_seconds", 0.0))
        gm_s = float(rec.get("gaming_seconds", 0.0))
        self.card_total.set_value(format_duration(tr_s))
        self.card_fg.set_value(format_duration(rec.get("foreground_seconds", 0.0)))
        self.card_idle.set_value(format_duration(max(0.0, tr_s - gm_s)))
        self.card_gaming.set_value(format_duration(gm_s))

        # Include in-progress sessions in timeline preview
        sessions = list(rec.get("sessions", []))
        if self.session_manager.active_foreground:
            sessions.append(self.session_manager.active_foreground)
        sessions.extend(self.session_manager.active_games)
        self.timeline_bar.set_sessions(sessions)

        # Last 7 days bar chart (None/missing days are 0-height bars labeled cleanly)
        labels: list[str] = []
        values: list[float] = []
        for offset in range(6, -1, -1):
            d = today - timedelta(days=offset)
            ds = d.isoformat()
            day_rec = rec if ds == self.session_manager.current_date else self.data_manager.load_daily(ds)
            labels.append(d.strftime("%a"))
            if day_rec is None:
                values.append(0.0)
            else:
                values.append(round(float(day_rec.get("foreground_seconds", 0.0)) / 3600.0, 2))
        self.week_chart.set_data(labels, values)

        # Top apps today (excluding Windows system/helper noise, ignored, and unlisted apps)
        ignore_sys = bool(self.data_manager.settings.get("ignore_system_processes", True))
        only_listed = bool(self.data_manager.settings.get("only_track_listed_apps", True))
        user_ignored = {str(x).lower().strip() for x in self.data_manager.settings.get("ignored_exes", [])}
        apps = {
            exe: a
            for exe, a in rec.get("apps", {}).items()
            if not is_ignored_exe(exe, ignore_system=ignore_sys, user_ignored=user_ignored)
            and (not only_listed or a.get("is_game"))
        }
        top_apps = sorted(
            apps.values(), key=lambda a: float(a.get("foreground_seconds", 0.0)), reverse=True
        )[:6]
        app_items = [
            (
                a.get("display_name", "App"),
                float(a.get("foreground_seconds", 0.0)),
                format_duration(float(a.get("foreground_seconds", 0.0))),
                CATEGORY_COLORS.get(a.get("category", "Other"), "#5B7CFA"),
            )
            for a in top_apps
            if float(a.get("foreground_seconds", 0.0)) > 0
        ]
        self.top_apps_bars.set_items(app_items)

        # Top games today (from sessions so active games also show)
        game_totals: dict[str, float] = {}
        for s in sessions:
            if s.get("type") == "game":
                gname = s.get("display_name", s.get("exe", "Game"))
                game_totals[gname] = game_totals.get(gname, 0.0) + float(s.get("duration", 0.0))
        game_items = [
            (name, secs, format_duration(secs), "#F43F5E")
            for name, secs in sorted(game_totals.items(), key=lambda kv: kv[1], reverse=True)[:5]
            if secs > 0
        ]
        self.top_games_bars.set_items(game_items)

        # Category breakdown today
        cats: dict[str, float] = {}
        for a in apps.values():
            fg_s = float(a.get("foreground_seconds", 0.0))
            if fg_s > 0:
                cat = a.get("category", "Other")
                cats[cat] = cats.get(cat, 0.0) + fg_s
        cat_items = [
            (cat, secs, format_duration(secs), CATEGORY_COLORS.get(cat, "#64748B"))
            for cat, secs in sorted(cats.items(), key=lambda kv: kv[1], reverse=True)
        ]
        self.cat_bars.set_items(cat_items)
