"""Small reusable UI helper widgets."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit, QWidget

from core.models import CATEGORY_COLORS


def make_category_badge(category: str) -> QLabel:
    color = CATEGORY_COLORS.get(category, "#64748B")
    badge = QLabel(category)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setStyleSheet(
        f"color: {color}; background-color: transparent; border: 1px solid {color}; "
        "border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 600;"
    )
    return badge


def make_search_bar(placeholder: str = "Search...", parent: QWidget | None = None) -> QLineEdit:
    edit = QLineEdit(parent)
    edit.setPlaceholderText(placeholder)
    edit.setClearButtonEnabled(True)
    edit.setMinimumWidth(220)
    return edit


def make_empty_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("MutedText")
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setWordWrap(True)
    lbl.setMinimumHeight(60)
    return lbl
