"""One Google sign-in shared by Gmail, Drive, Tasks and Calendar.

Setup (once): create an OAuth client of type "Desktop app" in Google Cloud
Console, download its JSON to ~/.config/teletraan/google-client.json, then run
`teletraan google login`. The token is saved to
~/.local/share/teletraan/google-token.json (readable only by you) and refreshed
automatically.

All scopes are requested together, so one consent covers every Google source.
Everything is read-only except Tasks, which Teletraan adds to and completes. An API still has to be enabled in the Cloud project before its
calls work.
"""

import json
import logging
import os
import threading

from teletraan import config

log = logging.getLogger(__name__)

CLIENT_FILE = config.CONFIG_DIR / "google-client.json"
TOKEN_FILE = config.DATA_DIR / "google-token.json"

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/calendar.readonly",
]


class NotSignedIn(Exception):
    """No usable token: run `teletraan google login`."""


def login(open_browser: bool = True) -> str:
    """Run the browser consent flow and save the token. Returns the account email."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not CLIENT_FILE.exists():
        raise NotSignedIn(f"missing {CLIENT_FILE}: download a Desktop app OAuth client JSON there")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
    # Loopback redirect on a random free port; the browser comes back here.
    creds = flow.run_local_server(port=0, open_browser=open_browser,
                                  authorization_prompt_message="Opening Google sign-in: {url}",
                                  success_message="Teletraan is signed in. You can close this tab.")
    _save(creds)
    session = GoogleSession()
    email = session.get("https://gmail.googleapis.com/gmail/v1/users/me/profile").json()["emailAddress"]
    _save(creds, email=email)
    return email


def logout() -> None:
    TOKEN_FILE.unlink(missing_ok=True)


def account() -> str | None:
    """The signed-in account's email, if known (used for links like ?authuser=...)."""
    try:
        return json.loads(TOKEN_FILE.read_text()).get("teletraan_account")
    except (OSError, ValueError):
        return None


def _save(creds, email: str | None = None) -> None:
    data = json.loads(creds.to_json())
    if email := email or account():
        data["teletraan_account"] = email
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = TOKEN_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, TOKEN_FILE)


class GoogleSession:
    """A requests session that adds the bearer token and refreshes it when it expires.

    Safe to share between threads: refreshing is serialized, and requests'
    connection pool handles concurrent calls.
    """

    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout
        self._lock = threading.Lock()
        self._session = None

    def _authorized(self):
        with self._lock:
            if self._session is None:
                from google.auth.transport.requests import AuthorizedSession
                from google.oauth2.credentials import Credentials
                from requests.adapters import HTTPAdapter

                if not TOKEN_FILE.exists():
                    raise NotSignedIn("not signed in to Google: run `teletraan google login`")
                # The scopes this token was actually granted. Asking for more here
                # would make the refresh fail; new scopes need a new login.
                creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
                session = AuthorizedSession(creds)
                # Enough pooled connections for a burst of parallel metadata fetches.
                session.mount("https://", HTTPAdapter(pool_connections=4, pool_maxsize=24))
                self._session = session
            return self._session

    def get(self, url: str, **params):
        return self.request("GET", url, params=params)

    def request(self, method: str, url: str, params: dict | None = None, json: dict | None = None):
        session = self._authorized()
        token_before = session.credentials.token
        response = session.request(method, url, params=params or None, json=json, timeout=self.timeout)
        if session.credentials.token != token_before:
            _save(session.credentials)  # it refreshed: keep the new access token
        if response.status_code == 401:
            raise NotSignedIn("Google rejected the token: run `teletraan google login` again")
        if response.status_code == 403 and "insufficient" in response.text.lower():
            raise NotSignedIn("Teletraan needs more Google access: run `teletraan google login` again")
        response.raise_for_status()
        return response

    def has_scope(self, scope: str) -> bool:
        """Whether the saved token was granted `scope` (False when not signed in)."""
        try:
            return scope in (self._authorized().credentials.scopes or ())
        except NotSignedIn:
            return False

    def close(self) -> None:
        with self._lock:
            if self._session is not None:
                self._session.close()
                self._session = None
