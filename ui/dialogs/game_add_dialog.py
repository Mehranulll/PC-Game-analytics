"""Dialog for adding or editing a game mapping in the local game catalogue."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from core.models import PLATFORMS


class GameAddDialog(QDialog):
    """Adds an executable -> (game name, platform) mapping."""

    def __init__(
        self,
        exe: str = "",
        name: str = "",
        platform: str = "Standalone",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Game Mapping" if exe else "Add Game to Catalogue")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(12)

        self.exe_edit = QLineEdit(exe)
        self.exe_edit.setPlaceholderText("e.g. mygame-win64-shipping.exe")
        if exe:
            self.exe_edit.setReadOnly(True)
        form.addRow("Executable:", self.exe_edit)

        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("e.g. My Favorite Game")
        form.addRow("Game Title:", self.name_edit)

        self.platform_combo = QComboBox()
        for plat in PLATFORMS:
            self.platform_combo.addItem(plat)
        idx = self.platform_combo.findText(platform)
        if idx >= 0:
            self.platform_combo.setCurrentIndex(idx)
        form.addRow("Platform:", self.platform_combo)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_accept(self) -> None:
        if not self.exe_edit.text().strip() or not self.name_edit.text().strip():
            QMessageBox.warning(self, "Missing Fields", "Please enter both an executable name and game title.")
            return
        self.accept()

    def get_values(self) -> dict[str, str]:
        return {
            "exe": self.exe_edit.text().strip().lower(),
            "name": self.name_edit.text().strip(),
            "platform": self.platform_combo.currentText(),
        }
