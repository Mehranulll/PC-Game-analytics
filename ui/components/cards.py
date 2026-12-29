"""Reusable KPI stat cards, section cards, and live tracking banner."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class StatCard(QFrame):
    """Compact metric card with uppercase label, bold value, accent bar, and sub-hint."""

    def __init__(
        self,
        label: str,
        value: str = "0s",
        hint: str = "",
        accent_color: str = "#5B7CFA",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(106)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 15, 18, 15)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        self._dot = QLabel()
        self._dot.setFixedSize(8, 8)
        self._dot.setStyleSheet(f"background-color: {accent_color}; border-radius: 4px;")
        top.addWidget(self._dot)

        self._label = QLabel(label.upper())
        self._label.setObjectName("StatLabel")
        top.addWidget(self._label)
        top.addStretch()
        root.addLayout(top)

        self._value = QLabel(value)
        self._value.setObjectName("StatValue")
        root.addWidget(self._value)

        self._hint = QLabel(hint)
        self._hint.setObjectName("StatHint")
        self._hint.setVisible(bool(hint))
        root.addWidget(self._hint)
        root.addStretch()

    def set_value(self, value: str, hint: str | None = None) -> None:
        self._value.setText(value)
        if hint is not None:
            self._hint.setText(hint)
            self._hint.setVisible(bool(hint))

    def set_accent(self, color: str) -> None:
        self._dot.setStyleSheet(f"background-color: {color}; border-radius: 4px;")


class SectionCard(QFrame):
    """Rounded container card with optional title, subtitle, and header-right widget slot."""

    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")

        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(20, 18, 20, 18)
        self.root_layout.setSpacing(12)

        if title:
            self.header_layout = QHBoxLayout()
            self.header_layout.setSpacing(10)
            title_col = QVBoxLayout()
            title_col.setSpacing(2)
            self.title_label = QLabel(title)
            self.title_label.setObjectName("SectionTitle")
            title_col.addWidget(self.title_label)
            if subtitle:
                self.subtitle_label = QLabel(subtitle)
                self.subtitle_label.setObjectName("MutedText")
                title_col.addWidget(self.subtitle_label)
            else:
                self.subtitle_label = None
            self.header_layout.addLayout(title_col)
            self.header_layout.addStretch()
            self.root_layout.addLayout(self.header_layout)

        self.body_layout = QVBoxLayout()
        self.body_layout.setSpacing(10)
        self.root_layout.addLayout(self.body_layout)


class LiveStatusBanner(QFrame):
    """Slim live status strip showing active foreground app, active game, idle, and session timer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 11, 16, 11)
        layout.setSpacing(14)

        self._dot = QLabel()
        self._dot.setFixedSize(10, 10)
        self._dot.setStyleSheet("background-color: #22C55E; border-radius: 5px;")
        layout.addWidget(self._dot)

        self._state_label = QLabel("Tracking Active")
        self._state_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(self._state_label)

        sep = QLabel("•")
        sep.setObjectName("MutedText")
        layout.addWidget(sep)

        self._fg_label = QLabel("Foreground: —")
        self._fg_label.setObjectName("MutedText")
        layout.addWidget(self._fg_label)

        self._game_label = QLabel("")
        self._game_label.setStyleSheet("color: #F43F5E; font-weight: 600;")
        self._game_label.setVisible(False)
        layout.addWidget(self._game_label)

        layout.addStretch()

        self._session_label = QLabel("Current session: —")
        self._session_label.setObjectName("MutedText")
        self._session_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._session_label)

    def update_state(
        self,
        state_text: str,
        dot_color: str,
        fg_text: str,
        session_text: str,
        game_text: str = "",
    ) -> None:
        self._dot.setStyleSheet(f"background-color: {dot_color}; border-radius: 5px;")
        self._state_label.setText(state_text)
        self._fg_label.setText(fg_text)
        self._session_label.setText(session_text)
        self._game_label.setText(game_text)
        self._game_label.setVisible(bool(game_text))
