"""Application catalogue: friendly names, default categories, aliases, and user overrides."""

from __future__ import annotations

import threading
from typing import Any

from core.game_detector import GameDetector
from core.models import CATEGORIES
from storage.data_manager import DataManager

# Built-in default classifications (exe_lower -> (display_name, category))
KNOWN_APPS: dict[str, tuple[str, str]] = {
    # Browsers
    "chrome.exe": ("Google Chrome", "Browsers"),
    "msedge.exe": ("Microsoft Edge", "Browsers"),
    "firefox.exe": ("Mozilla Firefox", "Browsers"),
    "brave.exe": ("Brave Browser", "Browsers"),
    "opera.exe": ("Opera", "Browsers"),
    "opera_gx.exe": ("Opera GX", "Browsers"),
    "vivaldi.exe": ("Vivaldi", "Browsers"),
    "arc.exe": ("Arc", "Browsers"),
    "zen.exe": ("Zen Browser", "Browsers"),
    "waterfox.exe": ("Waterfox", "Browsers"),
    # Development
    "code.exe": ("Visual Studio Code", "Development"),
    "code - insiders.exe": ("VS Code Insiders", "Development"),
    "cursor.exe": ("Cursor", "Development"),
    "devenv.exe": ("Visual Studio", "Development"),
    "pycharm64.exe": ("PyCharm", "Development"),
    "idea64.exe": ("IntelliJ IDEA", "Development"),
    "webstorm64.exe": ("WebStorm", "Development"),
    "clion64.exe": ("CLion", "Development"),
    "rider64.exe": ("Rider", "Development"),
    "goland64.exe": ("GoLand", "Development"),
    "androidstudio64.exe": ("Android Studio", "Development"),
    "sublime_text.exe": ("Sublime Text", "Development"),
    "notepad++.exe": ("Notepad++", "Development"),
    "windowsterminal.exe": ("Windows Terminal", "Development"),
    "powershell.exe": ("PowerShell", "Development"),
    "pwsh.exe": ("PowerShell 7", "Development"),
    "cmd.exe": ("Command Prompt", "Development"),
    "git-bash.exe": ("Git Bash", "Development"),
    "postman.exe": ("Postman", "Development"),
    "docker desktop.exe": ("Docker Desktop", "Development"),
    "python.exe": ("Python", "Development"),
    "pythonw.exe": ("Python", "Development"),
    "wt.exe": ("Windows Terminal", "Development"),
    "antigravity.exe": ("Antigravity", "Development"),
    # Communication
    "discord.exe": ("Discord", "Communication"),
    "slack.exe": ("Slack", "Communication"),
    "teams.exe": ("Microsoft Teams", "Communication"),
    "ms-teams.exe": ("Microsoft Teams", "Communication"),
    "zoom.exe": ("Zoom", "Communication"),
    "telegram.exe": ("Telegram", "Communication"),
    "whatsapp.exe": ("WhatsApp", "Communication"),
    "signal.exe": ("Signal", "Communication"),
    "thunderbird.exe": ("Thunderbird", "Communication"),
    "outlook.exe": ("Outlook", "Communication"),
    "olk.exe": ("Outlook", "Communication"),
    "skype.exe": ("Skype", "Communication"),
    # Productivity
    "winword.exe": ("Microsoft Word", "Productivity"),
    "excel.exe": ("Microsoft Excel", "Productivity"),
    "powerpnt.exe": ("Microsoft PowerPoint", "Productivity"),
    "onenote.exe": ("OneNote", "Productivity"),
    "notion.exe": ("Notion", "Productivity"),
    "obsidian.exe": ("Obsidian", "Productivity"),
    "todo.exe": ("Microsoft To Do", "Productivity"),
    "acrobat.exe": ("Adobe Acrobat", "Productivity"),
    "acrord32.exe": ("Adobe Reader", "Productivity"),
    "sumatrapdf.exe": ("SumatraPDF", "Productivity"),
    "photoshop.exe": ("Adobe Photoshop", "Productivity"),
    "illustrator.exe": ("Adobe Illustrator", "Productivity"),
    "figma.exe": ("Figma", "Productivity"),
    "blender.exe": ("Blender", "Productivity"),
    "canva.exe": ("Canva", "Productivity"),
    "notepad.exe": ("Notepad", "Productivity"),
    # Media
    "spotify.exe": ("Spotify", "Media"),
    "vlc.exe": ("VLC Media Player", "Media"),
    "mpv.exe": ("mpv", "Media"),
    "obs64.exe": ("OBS Studio", "Media"),
    "obs32.exe": ("OBS Studio", "Media"),
    "premiere pro.exe": ("Adobe Premiere Pro", "Media"),
    "adobe premiere pro.exe": ("Adobe Premiere Pro", "Media"),
    "afterfx.exe": ("Adobe After Effects", "Media"),
    "resolve.exe": ("DaVinci Resolve", "Media"),
    "audacity.exe": ("Audacity", "Media"),
    "wmplayer.exe": ("Windows Media Player", "Media"),
    "music.ui.exe": ("Media Player", "Media"),
    "photos.exe": ("Microsoft Photos", "Media"),
    "netflix.exe": ("Netflix", "Media"),
    # Utilities
    "explorer.exe": ("File Explorer", "Utilities"),
    "taskmgr.exe": ("Task Manager", "Utilities"),
    "systemsettings.exe": ("Windows Settings", "Utilities"),
    "control.exe": ("Control Panel", "Utilities"),
    "7zfm.exe": ("7-Zip", "Utilities"),
    "winrar.exe": ("WinRAR", "Utilities"),
    "everything.exe": ("Everything Search", "Utilities"),
    "powertoys.settings.exe": ("PowerToys", "Utilities"),
    "sharex.exe": ("ShareX", "Utilities"),
    "greenshot.exe": ("Greenshot", "Utilities"),
    "steam.exe": ("Steam Launcher", "Utilities"),
    "epicgameslauncher.exe": ("Epic Games Launcher", "Utilities"),
    "riotclientservices.exe": ("Riot Client", "Utilities"),
    "battle.net.exe": ("Battle.net Launcher", "Utilities"),
    "eadesktop.exe": ("EA App", "Utilities"),
    "ubisoftconnect.exe": ("Ubisoft Connect", "Utilities"),
    "xboxapp.exe": ("Xbox App", "Utilities"),
    "galaxyclient.exe": ("GOG Galaxy", "Utilities"),
    "msi_afterburner.exe": ("MSI Afterburner", "Utilities"),
    "msiafterburner.exe": ("MSI Afterburner", "Utilities"),
    "hwinfo64.exe": ("HWiNFO64", "Utilities"),
    "cpuz.exe": ("CPU-Z", "Utilities"),
    "gpuz.exe": ("GPU-Z", "Utilities"),
    "nvidia app.exe": ("NVIDIA App", "Utilities"),
    "nvidia overlay.exe": ("NVIDIA Overlay", "Utilities"),
    "calc.exe": ("Calculator", "Utilities"),
    "calculatorapp.exe": ("Calculator", "Utilities"),
    "snippingtool.exe": ("Snipping Tool", "Utilities"),
    "mspaint.exe": ("Paint", "Utilities"),
    "pc-analytics.exe": ("PC Analytics", "Utilities"),
}


def _prettify_exe(exe: str) -> str:
    stem = exe[:-4] if exe.lower().endswith(".exe") else exe
    stem = stem.replace("_", " ").replace("-", " ").strip()
    return stem.title() if stem else exe


class ApplicationManager:
    """Maintains persistent application metadata, aliases, and user classifications."""

    def __init__(self, data_manager: DataManager, game_detector: GameDetector) -> None:
        self._lock = threading.RLock()
        self.data_manager = data_manager
        self.game_detector = game_detector
        self._data: dict[str, Any] = self.data_manager.load_applications()
        self._alias_index: dict[str, str] = {}
        self._rebuild_alias_index()

    def _rebuild_alias_index(self) -> None:
        self._alias_index = {}
        for canonical, entry in self._data.get("apps", {}).items():
            for alias in entry.get("aliases", []):
                a = str(alias).lower().strip()
                if a:
                    self._alias_index[a] = canonical

    def resolve_canonical(self, exe: str) -> str:
        key = exe.lower().strip()
        with self._lock:
            return self._alias_index.get(key, key)

    def ensure_app(self, exe: str, raw_name: str | None = None) -> dict[str, Any]:
        """Ensure an app entry exists and return its resolved metadata dict."""
        key = self.resolve_canonical(exe)
        with self._lock:
            apps = self._data.setdefault("apps", {})
            if key not in apps:
                game_info = self.game_detector.detect_game(key)
                if game_info:
                    default_name = game_info["name"]
                    default_cat = "Games"
                elif key in KNOWN_APPS:
                    default_name, default_cat = KNOWN_APPS[key]
                else:
                    default_name = _prettify_exe(raw_name or key)
                    default_cat = "Other"

                apps[key] = {
                    "exe": key,
                    "display_name": default_name,
                    "category": default_cat,
                    "custom_name": None,
                    "custom_category": None,
                    "aliases": [],
                }
            return self.get_info(key)

    def get_info(self, exe: str) -> dict[str, Any]:
        key = self.resolve_canonical(exe)
        with self._lock:
            entry = self._data.get("apps", {}).get(key)
            if entry is None:
                game_info = self.game_detector.detect_game(key)
                if game_info:
                    name, cat = game_info["name"], "Games"
                elif key in KNOWN_APPS:
                    name, cat = KNOWN_APPS[key]
                else:
                    name, cat = _prettify_exe(key), "Other"
                return {
                    "exe": key,
                    "display_name": name,
                    "category": cat,
                    "custom_name": None,
                    "custom_category": None,
                    "aliases": [],
                    "is_game": bool(game_info),
                    "platform": game_info["platform"] if game_info else None,
                }

            game_info = self.game_detector.detect_game(key, user_override=entry)
            display_name = entry.get("custom_name") or (game_info["name"] if game_info else None) or entry.get("display_name") or _prettify_exe(key)
            category = entry.get("custom_category") or ("Games" if game_info else entry.get("category") or "Other")
            return {
                "exe": key,
                "display_name": display_name,
                "category": category,
                "custom_name": entry.get("custom_name"),
                "custom_category": entry.get("custom_category"),
                "aliases": list(entry.get("aliases", [])),
                "is_game": bool(game_info),
                "platform": game_info["platform"] if game_info else None,
            }

    def update_app(
        self,
        exe: str,
        custom_name: str | None = None,
        custom_category: str | None = None,
        aliases: list[str] | None = None,
    ) -> dict[str, Any]:
        key = exe.lower().strip()
        with self._lock:
            apps = self._data.setdefault("apps", {})
            if key not in apps:
                self.ensure_app(key)
            entry = apps[key]
            entry["custom_name"] = custom_name.strip() if custom_name and custom_name.strip() else None
            if custom_category and custom_category in CATEGORIES:
                entry["custom_category"] = custom_category
            elif custom_category == "" or custom_category is None:
                entry["custom_category"] = None
            if aliases is not None:
                cleaned = [a.lower().strip() for a in aliases if a.strip() and a.lower().strip() != key]
                entry["aliases"] = sorted(set(cleaned))
                self._rebuild_alias_index()
            self.save()
            return self.get_info(key)

    def get_all_apps(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self.get_info(k) for k in sorted(self._data.get("apps", {}).keys())]

    def save(self) -> None:
        with self._lock:
            self.data_manager.save_applications(self._data)

    def reload(self) -> None:
        with self._lock:
            self._data = self.data_manager.load_applications()
            self._rebuild_alias_index()
