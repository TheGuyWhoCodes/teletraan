"""Teletraan spike: can a Qt/QML launcher get keyboard focus on GNOME Wayland?

Run the same command from a GNOME custom shortcut:
  * first run          -> starts the resident daemon and shows the window
  * later runs         -> tiny client: passes this launch's XDG activation token
                          to the daemon over a Unix socket and exits (no Qt import)
  * --standalone       -> no daemon; a fresh process per hotkey (to compare)
  * --quit             -> stop the daemon

In the window: type to search apps, Enter launches with GIO,
Ctrl+Enter launches with gtk4-launch, Esc hides.
Everything is logged to spike/focus_test.log.
"""

import json
import os
import socket
import sys
import time

T_START = time.perf_counter()
HERE = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(HERE, "focus_test.log")
SOCK_PATH = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "teletraan-spike.sock")


def log(msg: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} [{os.getpid()}] {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a") as f:
        f.write(line + "\n")


def launch_token() -> str:
    return os.environ.get("XDG_ACTIVATION_TOKEN") or os.environ.get("DESKTOP_STARTUP_ID") or ""


def try_client(cmd: str) -> bool:
    """Send a command to a running daemon. Returns False if none is running."""
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(SOCK_PATH)
    except OSError:
        return False
    tok = launch_token()
    s.sendall((json.dumps({"cmd": cmd, "token": tok}) + "\n").encode())
    s.close()
    log(f"client: sent {cmd!r}, token={'yes (' + str(len(tok)) + ' chars)' if tok else 'NONE'}")
    return True


# --------------------------------------------------------------------------- client fast path
standalone = "--standalone" in sys.argv
if "--quit" in sys.argv:
    sys.exit(0 if try_client("quit") else 1)
if not standalone and try_client("toggle"):
    sys.exit(0)

# --------------------------------------------------------------------------- daemon / standalone
import subprocess  # noqa: E402

import gi  # noqa: E402

gi.require_version("Gio", "2.0")
gi.require_version("GioUnix", "2.0")
from gi.repository import Gio, GioUnix  # noqa: E402
from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtNetwork import QLocalServer  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402


class Backend(QObject):
    resultsChanged = Signal()
    statusChanged = Signal()

    def __init__(self):
        super().__init__()
        self._results: list[dict] = []
        self._status = ""

    @Property("QVariantList", notify=resultsChanged)
    def results(self):
        return self._results

    @Property(str, notify=statusChanged)
    def status(self):
        return self._status

    def set_status(self, s: str) -> None:
        self._status = s
        self.statusChanged.emit()
        log(s)

    @Slot(str)
    def search(self, query: str) -> None:
        out = []
        if query.strip():
            for group in GioUnix.DesktopAppInfo.search(query):
                for app_id in group:
                    info = GioUnix.DesktopAppInfo.new(app_id)
                    if info and info.should_show():
                        out.append({"id": app_id, "name": info.get_display_name(),
                                    "desc": info.get_description() or ""})
        self._results = out[:8]
        self.resultsChanged.emit()

    @Slot(int, bool)
    def launch(self, index: int, use_gtk_launch: bool) -> None:
        if not 0 <= index < len(self._results):
            return
        app_id = self._results[index]["id"]
        if use_gtk_launch:
            subprocess.Popen(["gtk4-launch", app_id.removesuffix(".desktop")],
                             start_new_session=True)
            how = "gtk4-launch"
        else:
            GioUnix.DesktopAppInfo.new(app_id).launch([], Gio.AppLaunchContext())
            how = "GIO"
        self.set_status(f"launched {app_id} via {how} -> did it come to the front WITH focus?")


app = QGuiApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
backend = Backend()
engine = QQmlApplicationEngine()
engine.rootContext().setContextProperty("backend", backend)
engine.load(QUrl.fromLocalFile(os.path.join(HERE, "Main.qml")))
win = engine.rootObjects()[0]
log(f"{'standalone' if standalone else 'daemon'} up: Qt {app.platformName()} platform, "
    f"startup {(time.perf_counter() - T_START) * 1000:.0f} ms (excluding interpreter start)")

state = {"n": 0, "t0": 0.0, "pending": False}


def on_active_changed():
    if win.isActive() and state["pending"]:
        state["pending"] = False
        backend.set_status(f"toggle #{state['n']}: FOCUSED in {(time.perf_counter() - state['t0']) * 1000:.0f} ms")
    elif not win.isActive() and win.isVisible() and not state["pending"]:
        win.hide()  # Raycast-style: clicking elsewhere dismisses
        if standalone:
            app.quit()


def check_focus(n: int):
    if state["pending"] and state["n"] == n:
        state["pending"] = False
        backend.set_status(f"toggle #{n}: NOT focused after 1 s (GNOME refused activation)")


def show(token: str):
    state["n"] += 1
    state["t0"] = time.perf_counter()
    state["pending"] = True
    log(f"toggle #{state['n']}: show, token={'yes' if token else 'NONE'}")
    if token:
        # Qt's Wayland plugin reads this when activating a window.
        os.environ["XDG_ACTIVATION_TOKEN"] = token
    win.show()
    win.raise_()
    win.requestActivate()
    n = state["n"]
    QTimer.singleShot(1000, lambda: check_focus(n))


def toggle(token: str):
    if win.isVisible() and win.isActive():
        log("toggle: hide (window was focused)")
        win.hide()
    else:
        show(token)


win.activeChanged.connect(on_active_changed)
win.hideRequested.connect(lambda: (win.hide(), standalone and app.quit()))

if not standalone:
    if os.path.exists(SOCK_PATH):
        os.unlink(SOCK_PATH)  # stale socket from a crashed daemon
    server = QLocalServer()
    if not server.listen(SOCK_PATH):
        sys.exit(f"cannot listen on {SOCK_PATH}: {server.errorString()}")

    def on_connection():
        conn = server.nextPendingConnection()

        def read():
            if not conn.canReadLine():
                return
            msg = json.loads(bytes(conn.readLine()).decode())
            conn.disconnectFromServer()
            if msg["cmd"] == "quit":
                log("daemon: quit")
                app.quit()
            else:
                toggle(msg.get("token", ""))

        conn.readyRead.connect(read)
        read()

    server.newConnection.connect(on_connection)

show(launch_token())
os.environ.pop("XDG_ACTIVATION_TOKEN", None)
os.environ.pop("DESKTOP_STARTUP_ID", None)
ret = app.exec()
if not standalone and os.path.exists(SOCK_PATH):
    os.unlink(SOCK_PATH)
sys.exit(ret)
