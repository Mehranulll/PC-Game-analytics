"""Windows process enumeration via psutil (privacy-safe: metadata only, no memory reads)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import psutil

logger = logging.getLogger(__name__)

# Background OS, driver, shell, and self executables excluded when ignore_system is enabled
SYSTEM_EXES = {
    "",
    "system",
    "system idle process",
    "registry",
    "memory compression",
    "memcompression",
    "vmmem",
    "vmms.exe",
    "vmcompute.exe",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "lsaiso.exe",
    "svchost.exe",
    "fontdrvhost.exe",
    "dwm.exe",
    "spoolsv.exe",
    "dashost.exe",
    "sihost.exe",
    "taskhostw.exe",
    "ctfmon.exe",
    "conhost.exe",
    "openconsole.exe",
    "dllhost.exe",
    "wudfhost.exe",
    "audiodg.exe",
    "searchindexer.exe",
    "searchprotocolhost.exe",
    "searchfilterhost.exe",
    "searchapp.exe",
    "searchhost.exe",
    "runtimebroker.exe",
    "sgrmbroker.exe",
    "securityhealthservice.exe",
    "securityhealthsystray.exe",
    "msmpeng.exe",
    "nissrv.exe",
    "tiworker.exe",
    "trustedinstaller.exe",
    "wmiprvse.exe",
    "unsecapp.exe",
    "winlogon.exe",
    "userinit.exe",
    "smartscreen.exe",
    "backgroundtaskhost.exe",
    "applicationframehost.exe",
    "startmenuexperiencehost.exe",
    "shellexperiencehost.exe",
    "shellhost.exe",
    "textinputhost.exe",
    "lockapp.exe",
    "widgets.exe",
    "widgetservice.exe",
    "crossdeviceservice.exe",
    "phoneexperiencehost.exe",
    "systemsettings.exe",
    "systemsettingsbroker.exe",
    "aggregatorhost.exe",
    "werfault.exe",
    "explorer.exe",
    "control.exe",
    "taskmgr.exe",
    "regedit.exe",
    "mmc.exe",
    "rundll32.exe",
    "msiexec.exe",
    "prevhost.exe",
    "sppsvc.exe",
    "mousocoreworker.exe",
    "compattelrunner.exe",
    "dxgiadaptercache.exe",
    "wuauclt.exe",
    "musnotification.exe",
    "winstore.app.exe",
    "msedgewebview2.exe",
    "helper.exe",
    "atiesrxx.exe",
    "atieclxx.exe",
    "amdfendrsr.exe",
    "amdrssrcext.exe",
    "amdrsserv.exe",
    "radeonsoftware.exe",
    "nvdisplay.container.exe",
    "nvcontainer.exe",
    "nvidia web helper.exe",
    "igfxem.exe",
    "igfxhk.exe",
    "igfxtray.exe",
    "bdredline.exe",
    "bdagent.exe",
    "officeclicktorun.exe",
    "onenotem.exe",
    "gamebar.exe",
    "gamebarftserver.exe",
    "gamingservices.exe",
    "gamingservicesnet.exe",
    "xboxpcappft.exe",
    "utorrentie.exe",
    "pc-analytics.exe",
    # Launcher web helpers, overlays, anti-cheat & error reporters
    "steamwebhelper.exe",
    "steamservice.exe",
    "steamerrorreporter.exe",
    "steamerrorreporter64.exe",
    "gameoverlayui.exe",
    "gameoverlayui64.exe",
    "epicwebhelper.exe",
    "eosoverlayrenderer-win64-shipping.exe",
    "eosoverlayrenderer-win32-shipping.exe",
    "easteamproxy.exe",
    "eabackgroundservice.exe",
    "socialclubhelper.exe",
    "rockstarerrorhandler.exe",
    "launcherpatcher.exe",
    "ubisoftgamelauncher.exe",
    "ubisoftgamelauncher64.exe",
    "riotclientux.exe",
    "riotclientuxrender.exe",
    "riotclientcrashhandler.exe",
    "vgc.exe",
    "vgtray.exe",
    "beservice.exe",
    "easyanticheat.exe",
    "easyanticheat_eos.exe",
}

# Substrings that reliably identify background helpers, crash handlers, and updaters
SYSTEM_SUBSTRINGS = (
    "crashhandler",
    "crashpad",
    "errorreporter",
    "errorhandler",
    "webhelper",
    "webview2",
    "telemetry",
    "clicktorun",
    "update.exe",
    "updater.exe",
    "vcredist",
    "overlayui",
)


def is_ignored_exe(
    exe: str,
    ignore_system: bool = True,
    user_ignored: set[str] | None = None,
) -> bool:
    """Return True if exe is a Windows/helper noise process or on the user's ignore list."""
    key = (exe or "").lower().strip()
    if not key:
        return True
    if user_ignored and key in user_ignored:
        return True
    if ignore_system:
        if key in SYSTEM_EXES:
            return True
        if any(sub in key for sub in SYSTEM_SUBSTRINGS):
            return True
    return False


@dataclass
class RunningApp:
    exe: str           # lowercase normalized executable name
    display_exe: str   # original casing seen
    pid_count: int
    pids: list[int]


class ProcessMonitor:
    """Enumerates running applications, grouping multi-process apps under one executable key."""

    def __init__(self, ignore_system: bool = True, ignored_exes: set[str] | None = None) -> None:
        self.ignore_system = ignore_system
        self.ignored_exes: set[str] = {x.lower().strip() for x in (ignored_exes or set()) if x.strip()}

    def get_running_apps(self) -> dict[str, RunningApp]:
        apps: dict[str, RunningApp] = {}
        try:
            proc_iter = psutil.process_iter(["pid", "name"])
        except Exception as exc:
            logger.warning("Process enumeration failed: %s", exc)
            return apps

        for proc in proc_iter:
            try:
                info = proc.info
                raw_name = (info.get("name") or "").strip()
                pid = info.get("pid")
                if not raw_name or pid is None:
                    continue
                exe_key = raw_name.lower()
                if is_ignored_exe(exe_key, self.ignore_system, self.ignored_exes):
                    continue
                if exe_key in apps:
                    apps[exe_key].pid_count += 1
                    apps[exe_key].pids.append(pid)
                else:
                    apps[exe_key] = RunningApp(
                        exe=exe_key,
                        display_exe=raw_name,
                        pid_count=1,
                        pids=[pid],
                    )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            except Exception as exc:
                logger.debug("Skipping process due to error: %s", exc)
                continue

        return apps
