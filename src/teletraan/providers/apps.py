"""Installed applications (including Flatpaks), via GIO.

GIO's own search (what the GNOME overview uses) also matches keywords,
generic names and executables: "browser" finds Firefox. We combine its
ranking with our own name scoring so abbreviations like "spt" -> Spotify work.
"""

import logging
import threading
from dataclasses import dataclass

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GioUnix", "2.0")
from gi.repository import Gio, GioUnix  # noqa: E402

from teletraan.search.matching import best_score  # noqa: E402
from teletraan.search.provider import Provider  # noqa: E402
from teletraan.search.types import Action, Result  # noqa: E402

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _App:
    id: str
    name: str
    name_lower: str
    description: str
    icon: str


def icon_spec(icon: Gio.Icon | None, fallback: str = "application-x-executable") -> str:
    """A Gio.Icon as our icon string: theme names joined by "|", or a file path."""
    if isinstance(icon, Gio.ThemedIcon):
        return "|".join([*icon.get_names(), fallback])
    if isinstance(icon, Gio.FileIcon) and icon.get_file().get_path():
        return icon.get_file().get_path()
    return fallback


class AppsProvider(Provider):
    name = "apps"
    title = "Applications"

    def __init__(self):
        self._apps: list[_App] = []
        self._lock = threading.Lock()

    def start(self) -> None:
        self._load()

    def on_show(self) -> None:
        self._load()  # cheap (a few ms); picks up newly installed apps

    def _load(self) -> None:
        apps = []
        for info in Gio.AppInfo.get_all():
            if not info.should_show() or not info.get_id():
                continue
            name = info.get_display_name() or info.get_name()
            apps.append(_App(info.get_id(), name, name.lower(),
                             info.get_description() or "", icon_spec(info.get_icon())))
        with self._lock:
            self._apps = apps

    def search(self, query, cancelled):
        q = query.strip().lower()
        if not q or len(q) > 100:  # pasted content, not an app name
            return []
        gio_tier: dict[str, int] = {}
        for tier, group in enumerate(GioUnix.DesktopAppInfo.search(query)):
            for app_id in group:
                gio_tier.setdefault(app_id, tier)

        with self._lock:
            apps = self._apps
        results = []
        for app in apps:
            score = best_score(q, app.name_lower)
            if app.id in gio_tier:  # matched a keyword, generic name or command
                score = max(score, 80.0 - 6.0 * gio_tier[app.id])
            if score > 0:
                results.append(Result(
                    id=f"app:{app.id}", title=app.name, subtitle=app.description,
                    icon=app.icon, kind="Application", provider=self.name,
                    score=score, payload=app.id,
                ))
        return results

    def actions(self, result):
        return [Action("open", "Open", "Enter"), Action("copy_id", "Copy App ID", "Ctrl+Shift+C")]

    def run(self, result, action_id):
        if action_id == "copy_id":
            from PySide6.QtGui import QGuiApplication

            QGuiApplication.clipboard().setText(result.payload)
            return
        info = GioUnix.DesktopAppInfo.new(result.payload)
        if info is None:
            log.warning("app %s no longer exists", result.payload)
            return
        info.launch([], Gio.AppLaunchContext())
