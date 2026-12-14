"""Gmail conversations as cloud cards, searched live (see cloud/gmail.py)."""

import logging
import threading
from datetime import datetime

from teletraan.cloud.gmail import Email, Gmail
from teletraan.cloud.google_auth import NotSignedIn
from teletraan.search.provider import Provider
from teletraan.search.types import Action, Feedback, Result, Section

log = logging.getLogger(__name__)

ICON_UNREAD = "mail-unread|internet-mail|mail-unread-symbolic"
ICON_READ = "mail-read|internet-mail|mail-read-symbolic"
ICON_ERROR = "dialog-warning|dialog-warning-symbolic"
LOGIN_COMMAND = "teletraan google login"


def short_date(when: datetime, now: datetime | None = None) -> str:
    """'14:05' today, 'Dec 3' this year, '2024-03-01' before that (local time)."""
    when = when.astimezone()
    now = (now or datetime.now()).astimezone()
    if when.date() == now.date():
        return when.strftime("%H:%M")
    if when.year == now.year:
        return f"{when:%b} {when.day}"
    return when.strftime("%Y-%m-%d")


class GmailProvider(Provider):
    name = "gmail"
    title = "Gmail"
    section = Section.CLOUD
    min_query = 3       # Gmail matches whole words; "ab" is rarely what you want
    delay = 0.25
    keywords = ("gm", "mail")

    def __init__(self, limit: int = 12):
        self._limit = limit
        self._gmail: Gmail | None = None

    def start(self) -> None:
        self._gmail = Gmail()
        # Open the connection now so the first real search skips the TLS handshake.
        threading.Thread(target=self._warm_up, name="gmail-warmup", daemon=True).start()

    def stop(self) -> None:
        if self._gmail:
            self._gmail.close()

    def _warm_up(self) -> None:
        try:
            self._gmail.session.get("https://gmail.googleapis.com/gmail/v1/users/me/profile")
        except NotSignedIn:
            log.info("Gmail: not signed in")
        except Exception:
            log.warning("Gmail warm-up failed", exc_info=True)

    def search(self, query, cancelled):
        try:
            emails = self._gmail.search(query.strip(), limit=self._limit, cancelled=cancelled)
        except NotSignedIn:
            return [self._error("Sign in to Gmail", f"Run: {LOGIN_COMMAND}", "signin")]
        except Exception as e:
            log.warning("Gmail search failed for %r", query, exc_info=True)
            return [self._error("Gmail search failed", _describe(e), "failed")]
        # Gmail already sorts newest first; keep that order.
        return [self._result(e, 100.0 - i * 0.5) for i, e in enumerate(emails)]

    def _result(self, e: Email, score: float) -> Result:
        marker = "● " if e.unread else ""
        return Result(
            id=f"gmail:{e.thread_id}", title=e.subject,
            subtitle=f"{marker}{e.sender} · {short_date(e.date)}",
            icon=ICON_UNREAD if e.unread else ICON_READ, kind="Gmail",
            provider=self.name, score=score, section=Section.CLOUD, payload=e,
        )

    def _error(self, title: str, subtitle: str, key: str) -> Result:
        return Result(id=f"gmail:error:{key}", title=title, subtitle=subtitle, icon=ICON_ERROR,
                      kind="Gmail", provider=self.name, score=0.0, section=Section.CLOUD,
                      payload=None)

    def actions(self, result):
        if result.payload is None:
            if result.id.endswith(":signin"):
                return [Action("copy_login", "Copy Command", "Enter")]
            return [Action("copy_error", "Copy Error", "Enter")]
        return [
            Action("open", "Open in Gmail", "Enter"),
            Action("copy_sender", "Copy Sender Address", "Ctrl+Enter"),
            Action("copy_link", "Copy Link", "Ctrl+Shift+C"),
        ]

    def run(self, result, action_id):
        from PySide6.QtGui import QGuiApplication

        clipboard = QGuiApplication.clipboard()
        email: Email | None = result.payload
        if action_id == "copy_login":
            clipboard.setText(LOGIN_COMMAND)
            return Feedback("Copied. Run it in a terminal, then search again")
        if action_id == "copy_error" or email is None:
            clipboard.setText(result.subtitle)
            return Feedback("Copied the error")
        url = email.url(self._gmail.account if self._gmail else None)
        if action_id == "copy_sender":
            clipboard.setText(email.sender_address)
            return Feedback(f"Copied {email.sender_address}")
        if action_id == "copy_link":
            clipboard.setText(url)
            return Feedback("Copied link to the conversation")
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        Gio.AppInfo.launch_default_for_uri(url, Gio.AppLaunchContext())
        return None


def _describe(e: Exception) -> str:
    import requests

    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"Google answered {e.response.status_code} {e.response.reason}"
    if isinstance(e, (requests.ConnectionError, requests.Timeout)):
        return "Couldn't reach Google (offline?)"
    return f"{type(e).__name__}: {e}"
