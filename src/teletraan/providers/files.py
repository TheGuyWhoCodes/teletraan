"""Files and folders by name, from Teletraan's own index."""

import functools
import logging
import os

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from teletraan.index.files import FileIndex  # noqa: E402
from teletraan.search.provider import Provider  # noqa: E402
from teletraan.search.types import Action, Result  # noqa: E402

log = logging.getLogger(__name__)
HOME = os.path.expanduser("~")


@functools.lru_cache(maxsize=512)
def _icon_for_extension(ext: str) -> str:
    content_type, _ = Gio.content_type_guess(f"x{ext}", None)
    return "|".join([*Gio.content_type_get_icon(content_type).get_names(), "text-x-generic"])


def _pretty_dir(path: str) -> str:
    parent = os.path.dirname(path)
    return "~" + parent[len(HOME):] if parent == HOME or parent.startswith(HOME + "/") else parent


class FilesProvider(Provider):
    name = "files"
    title = "Files"
    keywords = ("f", "files")

    def __init__(self, index: FileIndex):
        self._index = index

    def start(self) -> None:
        self._index.start()

    def stop(self) -> None:
        self._index.stop()

    def search(self, query, cancelled):
        results = []
        for hit in self._index.search(query):
            name = os.path.basename(hit.path)
            results.append(Result(
                id=f"file:{hit.path}", title=name, subtitle=_pretty_dir(hit.path),
                icon="folder" if hit.is_dir else _icon_for_extension(os.path.splitext(name)[1].lower()),
                kind="Folder" if hit.is_dir else "File", provider=self.name,
                score=hit.score, payload=hit.path,
            ))
        return results

    def actions(self, result):
        return [
            Action("open", "Open", "Enter"),
            Action("reveal", "Show in Files", "Ctrl+Enter"),
            Action("copy_path", "Copy Path", "Ctrl+Shift+C"),
        ]

    def run(self, result, action_id):
        path = result.payload
        if action_id == "copy_path":
            from PySide6.QtGui import QGuiApplication

            QGuiApplication.clipboard().setText(path)
        elif action_id == "reveal":
            self._show_in_file_manager(path)
        else:
            Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), Gio.AppLaunchContext())

    @staticmethod
    def _show_in_file_manager(path: str) -> None:
        """Open the containing folder with the file selected (Nautilus, Dolphin, ...)."""
        uri = Gio.File.new_for_path(path).get_uri()
        try:
            Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
                "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                "org.freedesktop.FileManager1", "ShowItems",
                GLib.Variant("(ass)", ([uri], "")), None, Gio.DBusCallFlags.NONE, 2000, None)
        except GLib.Error:
            log.exception("file manager D-Bus call failed; opening the folder instead")
            parent = Gio.File.new_for_path(os.path.dirname(path)).get_uri()
            Gio.AppInfo.launch_default_for_uri(parent, Gio.AppLaunchContext())
