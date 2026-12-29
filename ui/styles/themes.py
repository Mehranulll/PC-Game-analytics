"""Editorial dark and light QSS themes and color palettes for PC Analytics."""

from __future__ import annotations

DARK_PALETTE = {
    "name": "dark",
    "bg": "#0B0F17",
    "surface": "#121826",
    "surface_alt": "#182032",
    "surface_hover": "#1E293B",
    "border": "#243047",
    "border_subtle": "#1C2538",
    "text": "#F1F5F9",
    "text_muted": "#94A3B8",
    "text_dim": "#64748B",
    "accent": "#5B7CFA",
    "accent_hover": "#7490FB",
    "accent_soft": "#1B264A",
    "green": "#22C55E",
    "green_soft": "#122B22",
    "amber": "#F59E0B",
    "amber_soft": "#2F2412",
    "rose": "#F43F5E",
    "rose_soft": "#321521",
    "purple": "#8B5CF6",
    "cyan": "#06B6D4",
}

LIGHT_PALETTE = {
    "name": "light",
    "bg": "#F4F6FA",
    "surface": "#FFFFFF",
    "surface_alt": "#F1F5F9",
    "surface_hover": "#E8EDF5",
    "border": "#DCE3EE",
    "border_subtle": "#E6ECF5",
    "text": "#0F172A",
    "text_muted": "#475569",
    "text_dim": "#64748B",
    "accent": "#3B5BDB",
    "accent_hover": "#314CC2",
    "accent_soft": "#E9EEFF",
    "green": "#16A34A",
    "green_soft": "#DCFCE7",
    "amber": "#D97706",
    "amber_soft": "#FEF3C7",
    "rose": "#E11D48",
    "rose_soft": "#FFE4E6",
    "purple": "#7C3AED",
    "cyan": "#0891B2",
}


def get_palette(theme: str) -> dict[str, str]:
    return LIGHT_PALETTE if theme == "light" else DARK_PALETTE


def build_stylesheet(theme: str) -> str:
    p = get_palette(theme)
    return f"""
QWidget {{
    font-family: "Segoe UI", "Inter", system-ui, sans-serif;
    font-size: 13px;
    color: {p['text']};
}}

QMainWindow, QWidget#ContentArea {{
    background-color: {p['bg']};
}}

QScrollArea {{
    background: transparent;
    border: none;
}}

QScrollArea > QWidget > QWidget {{
    background: transparent;
}}

QWidget#Sidebar {{
    background-color: {p['surface']};
    border-right: 1px solid {p['border']};
}}

QLabel#BrandTitle {{
    font-size: 16px;
    font-weight: 700;
    color: {p['text']};
    letter-spacing: -0.2px;
}}

QLabel#BrandSubtitle {{
    font-size: 11px;
    color: {p['text_dim']};
}}

QLabel#PageTitle {{
    font-size: 24px;
    font-weight: 700;
    color: {p['text']};
    letter-spacing: -0.4px;
}}

QLabel#PageSubtitle {{
    font-size: 13px;
    color: {p['text_muted']};
}}

QLabel#SectionTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {p['text']};
}}

QLabel#MutedText {{
    color: {p['text_muted']};
    font-size: 12px;
}}

QLabel#StatLabel {{
    color: {p['text_muted']};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}

QLabel#StatValue {{
    color: {p['text']};
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.5px;
}}

QLabel#StatHint {{
    color: {p['text_dim']};
    font-size: 11px;
}}

QFrame#Card {{
    background-color: {p['surface']};
    border: 1px solid {p['border']};
    border-radius: 12px;
}}

QFrame#SubCard {{
    background-color: {p['surface_alt']};
    border: 1px solid {p['border_subtle']};
    border-radius: 10px;
}}

QPushButton#NavButton {{
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-radius: 9px;
    color: {p['text_muted']};
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}}

QPushButton#NavButton:hover {{
    background-color: {p['surface_hover']};
    color: {p['text']};
}}

QPushButton#NavButton[active="true"] {{
    background-color: {p['accent_soft']};
    color: {p['accent']};
    font-weight: 600;
}}

QPushButton {{
    background-color: {p['surface_alt']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    padding: 7px 14px;
    color: {p['text']};
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {p['surface_hover']};
}}

QPushButton:disabled {{
    color: {p['text_dim']};
    background-color: {p['surface_alt']};
}}

QPushButton#PrimaryButton {{
    background-color: {p['accent']};
    border: 1px solid {p['accent']};
    color: #FFFFFF;
    font-weight: 600;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {p['accent_hover']};
    border-color: {p['accent_hover']};
}}

QPushButton#DangerButton {{
    background-color: {p['rose_soft']};
    border: 1px solid {p['rose']};
    color: {p['rose']};
    font-weight: 600;
}}

QPushButton#DangerButton:hover {{
    background-color: {p['rose']};
    color: #FFFFFF;
}}

QLineEdit, QComboBox, QSpinBox, QDateEdit, QDoubleSpinBox {{
    background-color: {p['surface_alt']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    padding: 7px 10px;
    color: {p['text']};
    selection-background-color: {p['accent']};
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {{
    border-color: {p['accent']};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {p['surface']};
    border: 1px solid {p['border']};
    color: {p['text']};
    selection-background-color: {p['accent_soft']};
    selection-color: {p['accent']};
    outline: none;
}}

QTableWidget {{
    background-color: transparent;
    border: none;
    gridline-color: {p['border_subtle']};
    selection-background-color: {p['accent_soft']};
    selection-color: {p['text']};
    alternate-background-color: {p['surface_alt']};
}}

QTableWidget::item {{
    padding: 8px 10px;
    border-bottom: 1px solid {p['border_subtle']};
}}

QHeaderView::section {{
    background-color: transparent;
    color: {p['text_dim']};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.4px;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid {p['border']};
}}

QCheckBox {{
    spacing: 8px;
    color: {p['text']};
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid {p['border']};
    background-color: {p['surface_alt']};
}}

QCheckBox::indicator:checked {{
    background-color: {p['accent']};
    border-color: {p['accent']};
}}

QProgressBar {{
    background-color: {p['surface_alt']};
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {p['accent']};
    border-radius: 4px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {p['border']};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {p['text_dim']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: {p['border']};
    border-radius: 4px;
    min-width: 24px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

QDialog {{
    background-color: {p['surface']};
}}

QTabWidget::pane {{
    border: 1px solid {p['border']};
    border-radius: 10px;
    background-color: {p['surface']};
}}

QTabBar::tab {{
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    color: {p['text_muted']};
    background-color: transparent;
}}

QTabBar::tab:selected {{
    color: {p['accent']};
    background-color: {p['accent_soft']};
    font-weight: 600;
}}

QMenu {{
    background-color: {p['surface']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    padding: 6px;
}}

QMenu::item {{
    padding: 7px 16px;
    border-radius: 6px;
}}

QMenu::item:selected {{
    background-color: {p['accent_soft']};
    color: {p['accent']};
}}

QToolTip {{
    background-color: {p['surface']};
    border: 1px solid {p['border']};
    color: {p['text']};
    padding: 5px 8px;
    border-radius: 6px;
}}
"""
