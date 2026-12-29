"""Windows system tray integration built with PySide6 QSystemTrayIcon."""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


def create_app_icon(size: int = 64, status: str = "active") -> QIcon:
    """Render a crisp native vector PC Analytics icon with an optional status dot."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded square dark indigo badge
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#5B7CFA"))
    grad.setColorAt(1.0, QColor("#7C3AED"))
    path = QPainterPath()
    r = size * 0.22
    path.addRoundedRect(size * 0.06, size * 0.06, size * 0.88, size * 0.88, r, r)
    p.fillPath(path, grad)

    # Three ascending analytics bars
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    bar_w = size * 0.13
    gap = size * 0.08
    base_y = size * 0.76
    start_x = size * 0.22
    heights = [0.24, 0.42, 0.56]
    for idx, h_frac in enumerate(heights):
        bh = size * h_frac
        bx = start_x + idx * (bar_w + gap)
        by = base_y - bh
        p.drawRoundedRect(bx, by, bar_w, bh, bar_w * 0.35, bar_w * 0.35)

    # Status dot (bottom-right)
    if status in ("active", "paused"):
        dot_color = QColor("#22C55E") if status == "active" else QColor("#F59E0B")
        d = size * 0.24
        dx = size * 0.72
        dy = size * 0.72
        p.setBrush(QColor("#0F172A"))
        p.drawEllipse(int(dx - 2), int(dy - 2), int(d + 4), int(d + 4))
        p.setBrush(dot_color)
        p.drawEllipse(int(dx), int(dy), int(d), int(d))

    p.end()
    return QIcon(pixmap)


class TrayManager(QObject):
    """System tray icon and menu exposing full tracking & visibility controls."""

    open_dashboard_requested = Signal()
    pause_requested = Signal()
    resume_requested = Signal()
    restart_service_requested = Signal()
    open_data_folder_requested = Signal()
    exit_requested = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tray = QSystemTrayIcon(create_app_icon(64, "active"), parent)
        self._tray.setToolTip("PC Analytics — Tracking Active")

        self._menu = QMenu()
        self._open_action = QAction("Open Dashboard", self._menu)
        self._open_action.triggered.connect(self.open_dashboard_requested)
        self._menu.addAction(self._open_action)

        self._menu.addSeparator()
        self._status_action = QAction("Tracking Active", self._menu)
        self._status_action.setEnabled(False)
        self._menu.addAction(self._status_action)

        self._pause_action = QAction("Pause Tracking", self._menu)
        self._pause_action.triggered.connect(self.pause_requested)
        self._menu.addAction(self._pause_action)

        self._resume_action = QAction("Resume Tracking", self._menu)
        self._resume_action.triggered.connect(self.resume_requested)
        self._menu.addAction(self._resume_action)

        self._restart_action = QAction("Restart Tracking Service", self._menu)
        self._restart_action.triggered.connect(self.restart_service_requested)
        self._menu.addAction(self._restart_action)

        self._menu.addSeparator()
        self._data_action = QAction("Open Data Folder", self._menu)
        self._data_action.triggered.connect(self.open_data_folder_requested)
        self._menu.addAction(self._data_action)

        self._menu.addSeparator()
        self._exit_action = QAction("Exit Application", self._menu)
        self._exit_action.triggered.connect(self.exit_requested)
        self._menu.addAction(self._exit_action)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        self.set_status("active")

    def show(self) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def notify(self, title: str, message: str) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable() and self._tray.isVisible():
            self._tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 4000)

    def set_status(self, status: str) -> None:
        active = status == "active"
        self._status_action.setText("● Tracking Active" if active else "❚❚ Tracking Paused")
        self._pause_action.setEnabled(active)
        self._resume_action.setEnabled(not active)
        self._tray.setIcon(create_app_icon(64, "active" if active else "paused"))
        self._tray.setToolTip(
            "PC Analytics — Tracking Active" if active else "PC Analytics — Tracking Paused"
        )

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.open_dashboard_requested.emit()
