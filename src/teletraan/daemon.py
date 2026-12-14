"""The resident Teletraan process: owns the window, the providers and the socket.

Showing the window is the hot path. It's already built and hidden, so a
toggle just shows it and asks for focus (12-25 ms in the spike).
"""

import json
import logging
import os
import signal
import sys
from pathlib import Path

import shiboken6

from PySide6.QtCore import QObject, QTimer, QUrl
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtNetwork import QLocalServer
from PySide6.QtQml import QQmlApplicationEngine

from teletraan import config, ipc
from teletraan.index.files import FileIndex
from teletraan.providers.apps import AppsProvider
from teletraan.providers.files import FilesProvider
from teletraan.providers.gmail import GmailProvider
from teletraan.providers.tasks import TasksProvider
from teletraan.providers.json_tools import JsonProvider
from teletraan.search.engine import SearchEngine
from teletraan.search.frecency import Frecency
from teletraan.ui.bridge import Controller
from teletraan.ui.icons import IconProvider, TintedSvgProvider, configure_icon_theme

log = logging.getLogger("teletraan")
QML_MAIN = Path(__file__).parent / "ui" / "qml" / "Main.qml"


def _setup_logging() -> None:
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(config.STATE_DIR / "teletraan.log")],
    )


class LauncherWindow(QObject):
    """Show / hide / focus behaviour for the QML window."""

    def __init__(self, window, controller: Controller, providers):
        super().__init__()
        self._win = window
        self._controller = controller
        self._providers = providers
        self._had_focus = False
        window.activeChanged.connect(self._on_active_changed)
        window.hideRequested.connect(self.hide)
        controller.activated.connect(self.hide)

    def show(self, token: str = "") -> None:
        if token:
            os.environ["XDG_ACTIVATION_TOKEN"] = token  # read by Qt's Wayland plugin
        for p in self._providers:
            p.on_show()
        self._had_focus = False
        self._controller.shown.emit()
        self._win.show()
        self._win.raise_()
        self._win.requestActivate()

    def hide(self) -> None:
        self._win.hide()

    def toggle(self, token: str = "") -> None:
        if self._win.isVisible() and self._win.isActive():
            self.hide()
        else:
            self.show(token)

    def _on_active_changed(self) -> None:
        if self._win.isActive():
            self._had_focus = True
        elif self._win.isVisible() and self._had_focus:
            self.hide()  # clicked somewhere else: dismiss, like Raycast


def _listen(handle) -> QLocalServer:
    os.makedirs(ipc.RUNTIME_DIR, mode=0o700, exist_ok=True)
    if os.path.exists(ipc.SOCKET_PATH):
        os.unlink(ipc.SOCKET_PATH)  # left behind by a crashed daemon (cli checked nobody answers)
    server = QLocalServer()
    if not server.listen(ipc.SOCKET_PATH):
        raise RuntimeError(f"cannot listen on {ipc.SOCKET_PATH}: {server.errorString()}")

    def on_connection():
        conn = server.nextPendingConnection()

        def read():
            if not conn.canReadLine():
                return  # called before the data arrived; readyRead will call again
            line = bytes(conn.readLine()).decode()
            conn.disconnectFromServer()
            try:
                handle(json.loads(line))
            except (ValueError, KeyError):
                log.warning("bad IPC message: %r", line)

        conn.readyRead.connect(read)
        read()

    server.newConnection.connect(on_connection)
    return server


FONT_DIR = Path(__file__).parent / "ui" / "fonts"


def _load_fonts(app: QGuiApplication) -> None:
    """Register the bundled Inter and make it the default for every Text."""
    families = set()
    for path in sorted(FONT_DIR.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            log.warning("could not load font %s", path.name)
        families.update(QFontDatabase.applicationFontFamilies(font_id))
    if "Inter" in families:
        font = QFont("Inter")
        font.setHintingPreference(QFont.PreferNoHinting)  # Inter is designed unhinted
        app.setFont(font)


def run(show: bool) -> int:
    _setup_logging()
    cfg = config.load()
    log.info("starting; file roots: %s", ", ".join(map(str, cfg.files.roots)))

    app = QGuiApplication(sys.argv)
    app.setApplicationName("teletraan")
    app.setDesktopFileName("teletraan")
    app.setQuitOnLastWindowClosed(False)
    configure_icon_theme()
    _load_fonts(app)

    frecency = Frecency(config.DATA_DIR / "teletraan.db")
    controller_ref: list[Controller] = []  # the index reports status before the controller exists
    file_index = FileIndex(cfg.files, config.CACHE_DIR / "files.db",
                           on_status=lambda s: controller_ref and controller_ref[0].post_status(s))
    providers = [AppsProvider(), FilesProvider(file_index), JsonProvider(), GmailProvider(), TasksProvider()]
    engine = SearchEngine(providers, frecency)
    controller = Controller(engine, frecency, cfg.keywords)
    controller_ref.append(controller)

    qml = QQmlApplicationEngine()
    qml.addImageProvider("icon", IconProvider())
    qml.addImageProvider("tinted", TintedSvgProvider())
    qml.rootContext().setContextProperty("teletraan", controller)
    qml.load(QUrl.fromLocalFile(str(QML_MAIN)))
    if not qml.rootObjects():
        log.error("failed to load %s", QML_MAIN)
        return 1
    window = LauncherWindow(qml.rootObjects()[0], controller, providers)

    def handle(msg: dict) -> None:
        cmd = msg["cmd"]
        if cmd == "toggle":
            window.toggle(msg.get("token", ""))
        elif cmd == "show":
            window.show(msg.get("token", ""))
        elif cmd == "reindex":
            file_index.request_reindex()
        elif cmd == "quit":
            app.quit()

    server = _listen(handle)

    # Let Ctrl+C / SIGTERM stop the Qt loop (Python only handles signals between bytecodes).
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    wake = QTimer(interval=250, timeout=lambda: None)
    wake.start()

    for p in providers:
        p.start()
    if show:
        window.show(ipc.activation_token())
    os.environ.pop("XDG_ACTIVATION_TOKEN", None)
    os.environ.pop("DESKTOP_STARTUP_ID", None)

    try:
        return app.exec()
    finally:
        log.info("shutting down")
        shiboken6.delete(qml)  # tear the UI down before the objects it binds to
        server.close()
        engine.shutdown()
        for p in providers:
            p.stop()
        frecency.close()
        if os.path.exists(ipc.SOCKET_PATH):
            os.unlink(ipc.SOCKET_PATH)
