"""Trends page: daily/weekly usage, gaming trends, category distribution, and cycle comparisons."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.models import CATEGORY_COLORS, format_duration, now_local
from core.session_manager import SessionManager
from storage.data_manager import DataManager
from storage.report_manager import ReportManager
from ui.components.cards import SectionCard
from ui.components.charts import BarChartWidget, HorizontalBarsWidget, LineChartWidget


class TrendsPage(QWidget):
    """Historical trends with gap-aware line charts (unavailable days never faked as zero)."""

    def __init__(
        self,
        data_manager: DataManager,
        session_manager: SessionManager,
        report_manager: ReportManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self.session_manager = session_manager
        self.report_manager = report_manager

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

        header = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        title = QLabel("Trends")
        title.setObjectName("PageTitle")
        sub = QLabel("Daily and weekly trends — unavailable days appear as gaps, never fake zeros")
        sub.setObjectName("PageSubtitle")
        tcol.addWidget(title)
        tcol.addWidget(sub)
        header.addLayout(tcol)
        header.addStretch()

        self.range_combo = QComboBox()
        self.range_combo.addItem("Last 7 Days", 7)
        self.range_combo.addItem("Last 30 Days", 30)
        self.range_combo.addItem("Last 90 Days", 90)
        self.range_combo.setCurrentIndex(1)
        self.range_combo.currentIndexChanged.connect(self.refresh)
        header.addWidget(self.range_combo)
        root.addLayout(header)

        # Daily multi-series line chart
        daily_card = SectionCard(
            "Daily Usage Trends",
            "Foreground (green), Idle (amber), and Gaming (rose) hours per day",
        )
        self.daily_line = LineChartWidget(height=250, y_label="Hours")
        daily_card.body_layout.addWidget(self.daily_line)
        root.addWidget(daily_card)

        # Weekly totals chart
        weekly_card = SectionCard("Weekly Foreground Usage", "Aggregated foreground hours per week")
        self.weekly_bar = BarChartWidget(height=210, y_label="Hours")
        weekly_card.body_layout.addWidget(self.weekly_bar)
        root.addWidget(weekly_card)

        # Bottom split: category distribution + top apps in range
        bot = QHBoxLayout()
        bot.setSpacing(14)

        cat_card = SectionCard("Category Distribution", "Selected range foreground totals")
        self.cat_bars = HorizontalBarsWidget()
        cat_card.body_layout.addWidget(self.cat_bars)
        bot.addWidget(cat_card, 1)

        apps_card = SectionCard("Top Applications", "Selected range foreground totals")
        self.app_bars = HorizontalBarsWidget()
        apps_card.body_layout.addWidget(self.app_bars)
        bot.addWidget(apps_card, 1)
        root.addLayout(bot)

        # Reporting cycle comparison chart
        cycle_card = SectionCard(
            "Reporting Cycle Comparison",
            "Total foreground vs gaming hours across finalized 30-day cycles",
        )
        self.cycle_chart = BarChartWidget(height=190, y_label="Hours")
        cycle_card.body_layout.addWidget(self.cycle_chart)
        self._cycle_note = QLabel("")
        self._cycle_note.setObjectName("MutedText")
        cycle_card.body_layout.addWidget(self._cycle_note)
        root.addWidget(cycle_card)

        root.addStretch()

    def apply_theme(self, theme: str) -> None:
        self.daily_line.apply_theme(theme)
        self.weekly_bar.apply_theme(theme, "#5B7CFA" if theme == "dark" else "#3B5BDB")
        self.cycle_chart.apply_theme(theme, "#8B5CF6")

    def refresh(self) -> None:
        days = int(self.range_combo.currentData())
        today = now_local().date()

        labels: list[str] = []
        fg_series: list[float | None] = []
        idle_series: list[float | None] = []
        game_series: list[float | None] = []

        weekly_totals: dict[str, float] = defaultdict(float)
        cat_totals: dict[str, float] = defaultdict(float)
        app_totals: dict[str, dict] = {}

        for offset in range(days - 1, -1, -1):
            d = today - timedelta(days=offset)
            ds = d.isoformat()
            rec = self.session_manager.current_record if ds == self.session_manager.current_date else self.data_manager.load_daily(ds)
            labels.append(d.strftime("%m/%d"))

            if rec is None or not rec.get("has_data", False):
                fg_series.append(None)
                idle_series.append(None)
                game_series.append(None)
                continue

            fg_h = round(float(rec.get("foreground_seconds", 0.0)) / 3600.0, 2)
            tr_s = float(rec.get("tracking_seconds", 0.0))
            gm_s = float(rec.get("gaming_seconds", 0.0))
            idl_h = round(max(0.0, tr_s - gm_s) / 3600.0, 2)
            gm_h = round(gm_s / 3600.0, 2)
            fg_series.append(fg_h)
            idle_series.append(idl_h)
            game_series.append(gm_h)

            wk_key = f"W{d.isocalendar().week:02d}"
            weekly_totals[wk_key] += fg_h

            for exe, adata in rec.get("apps", {}).items():
                afg = float(adata.get("foreground_seconds", 0.0))
                if afg <= 0:
                    continue
                cat = adata.get("category", "Other")
                cat_totals[cat] += afg
                if exe not in app_totals:
                    app_totals[exe] = {"name": adata.get("display_name", exe), "cat": cat, "fg": 0.0}
                app_totals[exe]["fg"] += afg

        self.daily_line.set_series(
            labels,
            [
                ("Foreground", fg_series, "#22C55E"),
                ("Idle", idle_series, "#F59E0B"),
                ("Gaming", game_series, "#F43F5E"),
            ],
        )

        self.weekly_bar.set_data(list(weekly_totals.keys()), [round(v, 2) for v in weekly_totals.values()])

        cat_items = [
            (cat, secs, format_duration(secs), CATEGORY_COLORS.get(cat, "#64748B"))
            for cat, secs in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
        ]
        self.cat_bars.set_items(cat_items)

        top_apps = sorted(app_totals.values(), key=lambda x: x["fg"], reverse=True)[:7]
        app_items = [
            (a["name"], a["fg"], format_duration(a["fg"]), CATEGORY_COLORS.get(a["cat"], "#5B7CFA"))
            for a in top_apps
        ]
        self.app_bars.set_items(app_items)

        reports = self.report_manager.list_reports()
        if reports:
            c_labels = [f"Cycle #{int(r['cycle_number']):03d}" for r in reports]
            c_vals = [round(float(r.get("total_foreground_seconds", 0.0)) / 3600.0, 2) for r in reports]
            self.cycle_chart.set_data(c_labels, c_vals, "#8B5CF6")
            self._cycle_note.setText(f"{len(reports)} completed 30-day report(s) available for comparison.")
        else:
            self.cycle_chart.set_data([], [], "#8B5CF6")
            self._cycle_note.setText("No completed 30-day cycles yet. Cycle comparisons appear automatically after Day 30.")
