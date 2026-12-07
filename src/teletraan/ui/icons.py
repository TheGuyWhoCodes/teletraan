"""App and file icons for QML, as image://icon/<spec> URLs.

A spec is either an absolute image path or icon-theme names joined by "|",
tried in order (most specific first).
"""

import logging
import os
from urllib.parse import quote, unquote

from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtQuick import QQuickImageProvider

log = logging.getLogger(__name__)
FALLBACK = "application-x-executable"


def icon_url(spec: str) -> str:
    return "image://icon/" + quote(spec, safe="")


def configure_icon_theme() -> None:
    """Use the desktop's icon theme, and make sure Flatpak app icons are findable."""
    theme = "Adwaita"
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        theme = Gio.Settings.new("org.gnome.desktop.interface").get_string("icon-theme") or theme
    except Exception:
        log.warning("could not read the GNOME icon theme; using %s", theme)
    QIcon.setThemeName(theme)
    QIcon.setFallbackThemeName("hicolor")
    extra = [os.path.expanduser("~/.local/share/flatpak/exports/share/icons"),
             "/var/lib/flatpak/exports/share/icons"]
    paths = QIcon.themeSearchPaths()
    QIcon.setThemeSearchPaths(paths + [p for p in extra if os.path.isdir(p) and p not in paths])


class IconProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Pixmap)
        self._cache: dict[str, QIcon] = {}

    def requestPixmap(self, id_, size, requested_size):
        side = requested_size.width() if requested_size.width() > 0 else 64
        return self._icon(unquote(id_)).pixmap(side, side)

    def _icon(self, spec: str) -> QIcon:
        icon = self._cache.get(spec)
        if icon is None:
            icon = QIcon(spec) if spec.startswith("/") else QIcon()
            for name in ([] if spec.startswith("/") else spec.split("|")) + [FALLBACK]:
                if not icon.isNull():
                    break
                icon = QIcon.fromTheme(name)
            self._cache[spec] = icon
        return icon
