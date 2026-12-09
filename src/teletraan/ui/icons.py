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


ASSETS = os.path.join(os.path.dirname(__file__), "assets")


class TintedSvgProvider(QQuickImageProvider):
    """image://tinted/<name>/<color>: ui/assets/<name>.svg drawn in one color.

    The SVGs are single-color shapes; QML passes Theme colors (e.g. "#f2f2f3")
    so artwork follows the theme instead of being baked in.
    """

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id_, size, requested_size):
        from PySide6.QtCore import QByteArray, Qt
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtSvg import QSvgRenderer

        name, _, color = unquote(id_).partition("/")
        with open(os.path.join(ASSETS, os.path.basename(name) + ".svg"), encoding="utf-8") as f:
            svg = f.read()
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        target = requested_size if requested_size.isValid() and not requested_size.isEmpty() \
            else renderer.defaultSize() * 2
        image = QImage(target, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        # Keep the shape's alpha, replace its color.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(image.rect(), QColor(color or "#ffffff"))
        painter.end()
        return image
