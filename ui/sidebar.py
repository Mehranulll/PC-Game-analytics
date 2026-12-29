"""Left sidebar navigation with brand header, 7 page links, and live tracking status card."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from services.tray_manager import create_app_icon

NAV_ITEMS = [
    ("overview", "Overview"),
    ("applications", "Applications"),
    ("gaming", "Gaming"),
    ("timeline", "Activity Timeline"),
    ("trends", "Trends"),
    ("reports", "Reports"),
    ("settings", "Settings"),
]


class Sidebar(QWidget):
    """Persistent left navigation rail."""

    page_selected = Signal(str)
    toggle_tracking_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(226)
        self._buttons: dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 18, 14, 16)
        root.setSpacing(6)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(create_app_icon(34, "none").pixmap(34, 34))
        brand_row.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        brand_title = QLabel("PC Analytics")
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("100% Local • Offline")
        brand_sub.setObjectName("BrandSubtitle")
        title_col.addWidget(brand_title)
        title_col.addWidget(brand_sub)
        brand_row.addLayout(title_col)
        brand_row.addStretch()
        root.addLayout(brand_row)

        root.addSpacing(18)

        nav_label = QLabel("NAVIGATION")
        nav_label.setStyleSheet("font-size: 10px; font-weight: 700; letter-spacing: 0.8px; color: #64748B; padding-left: 12px;")
        root.addWidget(nav_label)
        root.addSpacing(4)

        for key, title in NAV_ITEMS:
            btn = QPushButton(title)
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=key: self.page_selected.emit(k))
            self._buttons[key] = btn
            root.addWidget(btn)

        root.addStretch()

        # Live tracking status footer card
        status_card = QFrame()
        status_card.setObjectName("SubCard")
        sc = QVBoxLayout(status_card)
        sc.setContentsMargins(12, 12, 12, 12)
        sc.setSpacing(8)

        row = QHBoxLayout()
        self._dot = QLabel()
        self._dot.setFixedSize(9, 9)
        self._dot.setStyleSheet("background-color: #22C55E; border-radius: 4px;")
        row.addWidget(self._dot)
        self._status_text = QLabel("Tracking Active")
        self._status_text.setStyleSheet("font-weight: 600; font-size: 12px;")
        row.addWidget(self._status_text)
        row.addStretch()
        sc.addLayout(row)

        self._toggle_btn = QPushButton("Pause Tracking")
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.clicked.connect(self.toggle_tracking_requested)
        sc.addWidget(self._toggle_btn)

        root.addWidget(status_card)
        self.set_active("overview")

    def set_active(self, page_key: str) -> None:
        for key, btn in self._buttons.items():
            btn.setProperty("active", key == page_key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def set_tracking_status(self, active: bool) -> None:
        if active:
            self._dot.setStyleSheet("background-color: #22C55E; border-radius: 4px;")
            self._status_text.setText("Tracking Active")
            self._toggle_btn.setText("Pause Tracking")
        else:
            self._dot.setStyleSheet("background-color: #F59E0B; border-radius: 4px;")
            self._status_text.setText("Tracking Paused")
            self._toggle_btn.setText("Resume Tracking")
