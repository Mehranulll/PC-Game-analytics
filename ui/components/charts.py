"""PyQtGraph charts and custom-painted timeline / category breakdown widgets."""

from __future__ import annotations

from datetime import datetime
from typing import Sequence

import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from core.models import CATEGORY_COLORS, format_duration
from ui.styles.themes import get_palette

pg.setConfigOptions(antialias=True, useOpenGL=False)


class BarChartWidget(QWidget):
    """Clean PyQtGraph vertical bar chart styled for dark and light themes."""

    def __init__(self, height: int = 220, y_label: str = "Hours", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        self._bar_color = "#5B7CFA"
        self._labels: list[str] = []
        self._values: list[float] = []
        self._bar_item: pg.BarGraphItem | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.plot = pg.PlotWidget()
        self.plot.setMinimumHeight(height)
        self.plot.setMaximumHeight(height + 120)
        self.plot.setMenuEnabled(False)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.hideButtons()
        self.plot.showGrid(x=False, y=True, alpha=0.14)
        self.plot.setLabel("left", y_label)
        self.plot.getViewBox().setDefaultPadding(0.08)

        layout.addWidget(self.plot)
        self.apply_theme("dark")

    def apply_theme(self, theme: str, bar_color: str | None = None) -> None:
        self._theme = theme
        p = get_palette(theme)
        if bar_color:
            self._bar_color = bar_color
        self.plot.setBackground(None)
        axis_pen = pg.mkPen(p["border"])
        text_color = p["text_muted"]
        for side in ("left", "bottom"):
            ax = self.plot.getAxis(side)
            ax.setPen(axis_pen)
            ax.setTextPen(text_color)
        if self._values:
            self.set_data(self._labels, self._values, self._bar_color)

    def set_data(self, labels: Sequence[str], values: Sequence[float], bar_color: str | None = None) -> None:
        self._labels = list(labels)
        self._values = [float(v) for v in values]
        if bar_color:
            self._bar_color = bar_color
        self.plot.clear()
        if not self._labels:
            return
        xs = list(range(len(self._labels)))
        bar = pg.BarGraphItem(
            x=xs,
            height=self._values,
            width=0.58,
            brush=pg.mkBrush(self._bar_color),
            pen=pg.mkPen(None),
        )
        self.plot.addItem(bar)
        # Keep tick labels readable when there are many bars
        step = max(1, len(self._labels) // 8)
        ticks = [(i, lbl) for i, lbl in enumerate(self._labels) if i % step == 0 or i == len(self._labels) - 1]
        self.plot.getAxis("bottom").setTicks([ticks])
        max_val = max(self._values) if self._values else 1.0
        self.plot.setYRange(0, max(1.0, max_val * 1.18))
        self.plot.setXRange(-0.6, max(0.6, len(self._labels) - 0.4))


class LineChartWidget(QWidget):
    """Multi-series PyQtGraph line chart for trends and comparisons."""

    def __init__(self, height: int = 230, y_label: str = "Hours", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        self._labels: list[str] = []
        self._series: list[tuple[str, list[float], str]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.plot = pg.PlotWidget()
        self.plot.setMinimumHeight(height)
        self.plot.setMenuEnabled(False)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.hideButtons()
        self.plot.showGrid(x=False, y=True, alpha=0.14)
        self.plot.setLabel("left", y_label)
        self._legend = self.plot.addLegend(offset=(10, 10))
        layout.addWidget(self.plot)
        self.apply_theme("dark")

    def apply_theme(self, theme: str) -> None:
        self._theme = theme
        p = get_palette(theme)
        self.plot.setBackground(None)
        for side in ("left", "bottom"):
            ax = self.plot.getAxis(side)
            ax.setPen(pg.mkPen(p["border"]))
            ax.setTextPen(p["text_muted"])
        if self._series:
            self.set_series(self._labels, self._series)

    def set_series(self, labels: Sequence[str], series: Sequence[tuple[str, Sequence[float | None], str]]) -> None:
        self._labels = list(labels)
        self._series = [(n, list(vals), c) for n, vals, c in series]
        self.plot.clear()
        self._legend.clear()
        if not self._labels:
            return
        max_y = 0.0
        for name, vals, color in self._series:
            # Split into contiguous non-None segments so unavailable days never show fake zeros
            seg_x: list[int] = []
            seg_y: list[float] = []
            first = True
            for i, v in enumerate(vals):
                if v is None:
                    if seg_x:
                        self.plot.plot(
                            seg_x,
                            seg_y,
                            pen=pg.mkPen(color, width=2.4),
                            symbol="o",
                            symbolSize=5,
                            symbolBrush=color,
                            symbolPen=None,
                            name=name if first else None,
                        )
                        first = False
                        seg_x, seg_y = [], []
                    continue
                seg_x.append(i)
                seg_y.append(float(v))
                if v > max_y:
                    max_y = float(v)
            if seg_x:
                self.plot.plot(
                    seg_x,
                    seg_y,
                    pen=pg.mkPen(color, width=2.4),
                    symbol="o",
                    symbolSize=5,
                    symbolBrush=color,
                    symbolPen=None,
                    name=name if first else None,
                )

        step = max(1, len(self._labels) // 8)
        ticks = [(i, lbl) for i, lbl in enumerate(self._labels) if i % step == 0 or i == len(self._labels) - 1]
        self.plot.getAxis("bottom").setTicks([ticks])
        self.plot.setYRange(0, max(1.0, max_y * 1.2))
        self.plot.setXRange(-0.3, max(0.3, len(self._labels) - 0.7))


class HorizontalBarsWidget(QWidget):
    """Ranked horizontal bars for top applications, games, or categories."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)

    def set_items(self, items: Sequence[tuple[str, float, str, str]]) -> None:
        """items: list of (label, value_seconds, right_text, hex_color)."""
        while self._layout.count():
            child = self._layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not items:
            empty = QLabel("No activity recorded yet.")
            empty.setObjectName("MutedText")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._layout.addWidget(empty)
            return

        max_val = max(v for _, v, _, _ in items) or 1.0
        for label, val, right_text, color in items:
            row = QWidget()
            rv = QVBoxLayout(row)
            rv.setContentsMargins(0, 0, 0, 0)
            rv.setSpacing(4)

            top = QHBoxLayout()
            name_lbl = QLabel(label)
            name_lbl.setStyleSheet("font-weight: 500;")
            val_lbl = QLabel(right_text)
            val_lbl.setObjectName("MutedText")
            top.addWidget(name_lbl)
            top.addStretch()
            top.addWidget(val_lbl)
            rv.addLayout(top)

            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setMaximum(1000)
            bar.setValue(int((val / max_val) * 1000))
            bar.setFixedHeight(7)
            bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {color}; border-radius: 3px; }}")
            rv.addWidget(bar)

            self._layout.addWidget(row)


class TimelineBarWidget(QWidget):
    """24-hour custom-painted activity timeline showing foreground, game, and idle blocks."""

    def __init__(self, height: int = 44, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(height + 20)
        self.setMaximumHeight(height + 26)
        self._bar_height = height
        self._sessions: list[dict] = []
        self._theme = "dark"
        self.setMouseTracking(True)

    def apply_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_sessions(self, sessions: list[dict]) -> None:
        self._sessions = list(sessions)
        self.update()

    def paintEvent(self, event) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        bar_rect = QRectF(0, 0, w, self._bar_height)

        # Rounded track background
        track_path = QPainterPath()
        track_path.addRoundedRect(bar_rect, 8, 8)
        painter.fillPath(track_path, QColor(p["surface_alt"]))
        painter.setClipPath(track_path)

        total_day_secs = 86400.0
        for s in self._sessions:
            stype = s.get("type")
            start_s = s.get("start")
            dur = float(s.get("duration", 0.0))
            if not start_s or dur <= 0:
                continue
            try:
                dt = datetime.fromisoformat(start_s)
            except ValueError:
                continue
            start_sec = dt.hour * 3600 + dt.minute * 60 + dt.second
            x = (start_sec / total_day_secs) * w
            sw = max(2.0, (dur / total_day_secs) * w)
            if stype == "idle":
                color = QColor(p["amber"])
                color.setAlpha(150)
                painter.fillRect(QRectF(x, 0, sw, self._bar_height), color)
            elif stype == "game":
                color = QColor(p["rose"])
                painter.fillRect(QRectF(x, self._bar_height * 0.62, sw, self._bar_height * 0.38), color)
            elif stype == "foreground":
                cat = s.get("category", "Other")
                color = QColor(CATEGORY_COLORS.get(cat, p["accent"]))
                painter.fillRect(QRectF(x, 0, sw, self._bar_height * 0.68), color)

        painter.setClipping(False)
        painter.setPen(QColor(p["border"]))
        painter.drawRoundedRect(bar_rect, 8, 8)

        # Hour labels
        painter.setPen(QColor(p["text_dim"]))
        font = QFont("Segoe UI", 8)
        painter.setFont(font)
        for hour in (0, 3, 6, 9, 12, 15, 18, 21, 24):
            x = (hour / 24.0) * w
            label = f"{hour:02d}:00" if hour < 24 else "24:00"
            if hour == 0:
                painter.drawText(int(x), self._bar_height + 14, label)
            elif hour == 24:
                painter.drawText(int(x - 32), self._bar_height + 14, label)
            else:
                painter.drawText(int(x - 16), self._bar_height + 14, label)
        painter.end()

    def mouseMoveEvent(self, event) -> None:
        if self.width() <= 0:
            return
        sec_at = (event.position().x() / self.width()) * 86400.0
        matches: list[str] = []
        for s in self._sessions:
            try:
                dt = datetime.fromisoformat(s.get("start", ""))
            except ValueError:
                continue
            start_sec = dt.hour * 3600 + dt.minute * 60 + dt.second
            dur = float(s.get("duration", 0.0))
            if start_sec <= sec_at <= start_sec + dur + 60:
                stype = s.get("type")
                name = "Idle" if stype == "idle" else s.get("display_name", s.get("exe", "App"))
                matches.append(f"{name} ({format_duration(dur)})")
                if len(matches) >= 3:
                    break
        self.setToolTip("\n".join(matches) if matches else "")
