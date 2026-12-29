"""Dialog for customizing an application's display name, category, and executable aliases."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from core.models import CATEGORIES


class AppEditDialog(QDialog):
    """Lets users override display name, category (including Games), and aliases."""

    def __init__(self, app_info: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Classify Application — {app_info.get('exe', '')}")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(12)

        exe_lbl = QLabel(app_info.get("exe", ""))
        exe_lbl.setStyleSheet("font-weight: 600;")
        form.addRow("Executable:", exe_lbl)

        self.name_edit = QLineEdit(app_info.get("custom_name") or "")
        self.name_edit.setPlaceholderText(app_info.get("display_name", "Custom name"))
        form.addRow("Display Name:", self.name_edit)

        self.category_combo = QComboBox()
        self.category_combo.addItem("Auto-detect (Default)", "")
        for cat in CATEGORIES:
            self.category_combo.addItem(cat, cat)
        current_custom = app_info.get("custom_category") or ""
        idx = self.category_combo.findData(current_custom)
        if idx >= 0:
            self.category_combo.setCurrentIndex(idx)
        form.addRow("Category:", self.category_combo)

        self.aliases_edit = QLineEdit(", ".join(app_info.get("aliases", [])))
        self.aliases_edit.setPlaceholderText("e.g. game_dx12.exe, game_launcher_alt.exe")
        form.addRow("Aliases:", self.aliases_edit)

        layout.addLayout(form)

        note = QLabel(
            "Setting category to 'Games' tracks this executable as a game automatically. "
            "Aliases group alternate executables under this app."
        )
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_values(self) -> dict:
        raw_aliases = self.aliases_edit.text().split(",")
        aliases = [a.strip().lower() for a in raw_aliases if a.strip()]
        return {
            "custom_name": self.name_edit.text().strip() or None,
            "custom_category": self.category_combo.currentData() or None,
            "aliases": aliases,
        }
