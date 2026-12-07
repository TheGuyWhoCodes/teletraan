"""Messages between the `teletraan` command and the running daemon.

Standard library only: the hotkey runs this path on every press, so it must
not import Qt or anything heavy.
"""

import json
import os
import socket

RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/teletraan-{os.getuid()}"
SOCKET_PATH = os.path.join(RUNTIME_DIR, "teletraan.sock")


def activation_token() -> str:
    """The Wayland focus token our launcher (e.g. a GNOME shortcut) gave us, if any."""
    return os.environ.get("XDG_ACTIVATION_TOKEN") or os.environ.get("DESKTOP_STARTUP_ID") or ""


def send(cmd: str, **fields) -> bool:
    """Send one command to the daemon. Returns False if no daemon is listening."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(SOCKET_PATH)
            s.sendall((json.dumps({"cmd": cmd, **fields}) + "\n").encode())
        return True
    except OSError:
        return False
