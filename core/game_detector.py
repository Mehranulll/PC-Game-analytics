"""Local offline game detection from executable names and user-editable catalogue."""

from __future__ import annotations

from typing import Any

from storage.data_manager import DataManager


class GameDetector:
    """Identifies games from executables without requiring any launcher to run.

    Launchers (Steam, Epic, Riot Client, Battle.net, EA Desktop, etc.) are
    explicitly excluded so having a launcher open never counts as gaming.
    """

    def __init__(self, data_manager: DataManager) -> None:
        self.data_manager = data_manager
        self._launchers: set[str] = set()
        self._games: dict[str, dict[str, str]] = {}
        self.reload()

    def reload(self) -> None:
        catalogue = self.data_manager.load_game_catalogue()
        self._launchers = {str(x).lower().strip() for x in catalogue.get("launchers", [])}
        self._games = {}
        for exe, meta in catalogue.get("games", {}).items():
            key = str(exe).lower().strip()
            if isinstance(meta, str):
                self._games[key] = {"name": meta, "platform": "Custom"}
            elif isinstance(meta, dict):
                self._games[key] = {
                    "name": str(meta.get("name") or exe),
                    "platform": str(meta.get("platform") or "Standalone"),
                }

    def is_launcher(self, exe: str) -> bool:
        return exe.lower().strip() in self._launchers

    def detect_game(self, exe: str, user_override: dict[str, Any] | None = None) -> dict[str, str] | None:
        """Return {'name': ..., 'platform': ...} if exe is a game, else None."""
        key = exe.lower().strip()
        if not key or self.is_launcher(key):
            return None

        # User classification takes highest precedence
        if user_override is not None:
            custom_cat = user_override.get("custom_category")
            if custom_cat == "Games":
                name = (
                    user_override.get("custom_name")
                    or self._games.get(key, {}).get("name")
                    or user_override.get("display_name")
                    or key
                )
                platform = self._games.get(key, {}).get("platform", "Custom")
                return {"name": name, "platform": platform}
            if custom_cat and custom_cat != "Games":
                return None

        return self._games.get(key)

    def is_game(self, exe: str, user_override: dict[str, Any] | None = None) -> bool:
        return self.detect_game(exe, user_override) is not None

    def get_all_games(self) -> dict[str, dict[str, str]]:
        return dict(self._games)

    def add_or_update_game(self, exe: str, name: str, platform: str = "Custom") -> None:
        key = exe.lower().strip()
        if not key:
            return
        catalogue = self.data_manager.load_game_catalogue()
        catalogue.setdefault("games", {})[key] = {
            "name": name.strip() or key,
            "platform": platform.strip() or "Custom",
        }
        self.data_manager.save_game_catalogue(catalogue)
        self._games[key] = catalogue["games"][key]

    def remove_game(self, exe: str) -> bool:
        key = exe.lower().strip()
        catalogue = self.data_manager.load_game_catalogue()
        if key in catalogue.get("games", {}):
            del catalogue["games"][key]
            self.data_manager.save_game_catalogue(catalogue)
            self._games.pop(key, None)
            return True
        return False
