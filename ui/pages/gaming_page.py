"""Dedicated Gaming dashboard: totals, per-game stats, longest session, daily chart, history."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.game_detector import GameDetector
from core.models import format_duration, now_local
from core.session_manager import SessionManager
from storage.data_manager import DataManager
from ui.components.cards import SectionCard, StatCard
from ui.components.charts import BarChartWidget
from ui.dialogs.game_add_dialog import GameAddDialog


class GamingPage(QWidget):
    """Comprehensive gaming analytics page powered strictly by actual game sessions."""

    catalogue_changed = Signal()

    def __init__(
        self,
        data_manager: DataManager,
        game_detector: GameDetector,
        session_manager: SessionManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self.game_detector = game_detector
        self.session_manager = session_manager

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
        title = QLabel("Gaming")
        title.setObjectName("PageTitle")
        sub = QLabel("Counted while any executable in your tracked game list is running (edit list in Settings or + Add Game)")
        sub.setObjectName("PageSubtitle")
        tcol.addWidget(title)
        tcol.addWidget(sub)
        header.addLayout(tcol)
        header.addStretch()

        add_btn = QPushButton("+ Add Game")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._add_game)
        header.addWidget(add_btn)
        root.addLayout(header)

        # KPI cards
        kpis = QGridLayout()
        kpis.setSpacing(14)
        self.card_total = StatCard("Total Gaming Time", "0s", "All recorded days", "#F43F5E")
        self.card_sessions = StatCard("Sessions", "0", "Completed + active", "#8B5CF6")
        self.card_avg = StatCard("Average Session", "0s", "Per game launch", "#3B82F6")
        self.card_longest = StatCard("Longest Session", "0s", "No games yet", "#F59E0B")
        kpis.addWidget(self.card_total, 0, 0)
        kpis.addWidget(self.card_sessions, 0, 1)
        kpis.addWidget(self.card_avg, 0, 2)
        kpis.addWidget(self.card_longest, 0, 3)
        root.addLayout(kpis)

        # 14-day gaming bar chart
        chart_card = SectionCard("Daily Gaming Activity (Last 14 Days)", "Hours played per day")
        self.daily_chart = BarChartWidget(height=210, y_label="Hours")
        chart_card.body_layout.addWidget(self.daily_chart)
        root.addWidget(chart_card)

        # Individual game statistics table
        games_card = SectionCard("Game Statistics", "Per-game totals, session counts, averages, and longest sessions")
        self.games_table = QTableWidget(0, 6)
        self.games_table.setHorizontalHeaderLabels([
            "Game", "Platform", "Total Time", "Sessions", "Avg Session", "Longest"
        ])
        self.games_table.setAlternatingRowColors(True)
        self.games_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.games_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.games_table.verticalHeader().setVisible(False)
        self.games_table.setMinimumHeight(200)
        hdr = self.games_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 6):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        games_card.body_layout.addWidget(self.games_table)
        root.addWidget(games_card)

        # Recent gaming sessions history
        hist_card = SectionCard("Recent Gaming Sessions", "Latest recorded launches")
        self.sessions_table = QTableWidget(0, 4)
        self.sessions_table.setHorizontalHeaderLabels(["Game", "Date", "Started", "Duration"])
        self.sessions_table.setAlternatingRowColors(True)
        self.sessions_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.sessions_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.sessions_table.verticalHeader().setVisible(False)
        self.sessions_table.setMinimumHeight(180)
        sh = self.sessions_table.horizontalHeader()
        sh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 4):
            sh.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        hist_card.body_layout.addWidget(self.sessions_table)
        root.addWidget(hist_card)
        root.addStretch()

    def apply_theme(self, theme: str) -> None:
        self.daily_chart.apply_theme(theme, "#F43F5E")

    def _add_game(self) -> None:
        dlg = GameAddDialog(parent=self)
        if dlg.exec():
            vals = dlg.get_values()
            self.game_detector.add_or_update_game(vals["exe"], vals["name"], vals["platform"])
            self.catalogue_changed.emit()
            self.refresh()

    def refresh(self) -> None:
        today = now_local().date()
        today_str = today.isoformat()
        all_dates = self.data_manager.list_daily_dates()
        if today_str not in all_dates:
            all_dates.append(today_str)

        game_stats: dict[str, dict] = {}
        all_sessions: list[dict] = []
        daily_gaming: dict[str, float] = defaultdict(float)

        for ds in sorted(set(all_dates)):
            rec = self.session_manager.current_record if ds == self.session_manager.current_date else self.data_manager.load_daily(ds)
            if not rec:
                continue
            daily_gaming[ds] += float(rec.get("gaming_seconds", 0.0))
            sessions = list(rec.get("sessions", []))
            if ds == self.session_manager.current_date:
                sessions.extend(self.session_manager.active_games)
            for s in sessions:
                if s.get("type") != "game":
                    continue
                dur = float(s.get("duration", 0.0))
                if dur <= 0:
                    continue
                exe = s.get("exe", "unknown")
                if exe not in game_stats:
                    game_stats[exe] = {
                        "name": s.get("display_name", exe),
                        "platform": s.get("platform", "Standalone"),
                        "total": 0.0,
                        "sessions": 0,
                        "longest": 0.0,
                    }
                g = game_stats[exe]
                g["total"] += dur
                g["sessions"] += 1
                g["longest"] = max(g["longest"], dur)
                all_sessions.append({
                    "name": s.get("display_name", exe),
                    "date": ds,
                    "start": s.get("start", ""),
                    "duration": dur,
                })

        total_time = sum(g["total"] for g in game_stats.values())
        total_sessions = sum(g["sessions"] for g in game_stats.values())
        avg_sess = (total_time / total_sessions) if total_sessions else 0.0
        longest_item = max(all_sessions, key=lambda x: x["duration"], default=None)

        self.card_total.set_value(format_duration(total_time))
        self.card_sessions.set_value(str(total_sessions))
        self.card_avg.set_value(format_duration(avg_sess))
        if longest_item:
            self.card_longest.set_value(format_duration(longest_item["duration"]), longest_item["name"])
        else:
            self.card_longest.set_value("0s", "No sessions yet")

        # 14-day chart
        labels, vals = [], []
        for offset in range(13, -1, -1):
            d = today - timedelta(days=offset)
            labels.append(d.strftime("%m/%d"))
            vals.append(round(daily_gaming.get(d.isoformat(), 0.0) / 3600.0, 2))
        self.daily_chart.set_data(labels, vals, "#F43F5E")

        # Games table
        ordered_games = sorted(game_stats.values(), key=lambda x: x["total"], reverse=True)
        self.games_table.setRowCount(len(ordered_games))
        for i, g in enumerate(ordered_games):
            avg = g["total"] / g["sessions"] if g["sessions"] else 0.0
            self.games_table.setItem(i, 0, QTableWidgetItem(g["name"]))
            self.games_table.setItem(i, 1, QTableWidgetItem(g["platform"]))
            self.games_table.setItem(i, 2, QTableWidgetItem(format_duration(g["total"])))
            self.games_table.setItem(i, 3, QTableWidgetItem(str(g["sessions"])))
            self.games_table.setItem(i, 4, QTableWidgetItem(format_duration(avg)))
            self.games_table.setItem(i, 5, QTableWidgetItem(format_duration(g["longest"])))

        # Recent sessions table
        all_sessions.sort(key=lambda x: x["start"], reverse=True)
        recent = all_sessions[:40]
        self.sessions_table.setRowCount(len(recent))
        for i, s in enumerate(recent):
            started = "—"
            if s["start"]:
                try:
                    started = datetime.fromisoformat(s["start"]).strftime("%H:%M:%S")
                except ValueError:
                    started = s["start"]
            self.sessions_table.setItem(i, 0, QTableWidgetItem(s["name"]))
            self.sessions_table.setItem(i, 1, QTableWidgetItem(s["date"]))
            self.sessions_table.setItem(i, 2, QTableWidgetItem(started))
            self.sessions_table.setItem(i, 3, QTableWidgetItem(format_duration(s["duration"])))
