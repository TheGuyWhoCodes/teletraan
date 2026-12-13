"""Gmail as a data source: live search, no local copy.

What you type goes to Gmail as-is, so Gmail's own search syntax works
(`from:alice`, `is:unread`, `has:attachment`, `newer_than:7d`, ...).

One search is two steps:
  1. messages.list with q=<query>: ids only, newest first.
  2. messages.get (format=metadata) for each id, in parallel: subject, sender,
     date, snippet and labels, but not the body.
Messages from the same thread are folded into one result (the newest), the way
Gmail's own list shows conversations.
"""

import html
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import getaddresses
from typing import Callable
from urllib.parse import quote

from teletraan.cloud.google_auth import GoogleSession, account

log = logging.getLogger(__name__)

API = "https://gmail.googleapis.com/gmail/v1/users/me"
METADATA_FIELDS = "id,threadId,snippet,labelIds,internalDate,payload/headers"
MAX_PARALLEL = 16   # one wave for a full page of results


@dataclass(frozen=True)
class Email:
    id: str
    thread_id: str
    subject: str
    sender: str            # display name, or the address when there is no name
    sender_address: str
    date: datetime         # when Gmail received it, timezone-aware
    snippet: str           # Gmail's plain-text preview of the body
    labels: frozenset[str] = field(default_factory=frozenset)

    @property
    def unread(self) -> bool:
        return "UNREAD" in self.labels

    @property
    def starred(self) -> bool:
        return "STARRED" in self.labels

    def url(self, account_email: str | None = None) -> str:
        """Open the conversation in Gmail on the web, in the right account."""
        user = f"?authuser={quote(account_email)}" if account_email else ""
        return f"https://mail.google.com/mail/{user}#all/{self.thread_id}"


def parse_message(raw: dict) -> Email:
    """Turn a messages.get(format=metadata) response into an Email."""
    headers = {h["name"].lower(): h["value"] for h in raw.get("payload", {}).get("headers", [])}
    name, address = (getaddresses([headers.get("from", "")]) or [("", "")])[0]
    millis = int(raw.get("internalDate") or 0)
    return Email(
        id=raw["id"],
        thread_id=raw.get("threadId", raw["id"]),
        subject=headers.get("subject", "").strip() or "(no subject)",
        sender=name.strip() or address or "(unknown sender)",
        sender_address=address,
        date=datetime.fromtimestamp(millis / 1000, tz=timezone.utc),
        snippet=html.unescape(raw.get("snippet", "")),  # snippets come HTML-escaped
        labels=frozenset(raw.get("labelIds", [])),
    )


def newest_per_thread(emails: list[Email]) -> list[Email]:
    """One email per conversation (the newest), newest conversation first."""
    best: dict[str, Email] = {}
    for e in emails:
        if e.thread_id not in best or e.date > best[e.thread_id].date:
            best[e.thread_id] = e
    return sorted(best.values(), key=lambda e: e.date, reverse=True)


class Gmail:
    def __init__(self, session: GoogleSession | None = None):
        self.session = session or GoogleSession()
        self._pool = ThreadPoolExecutor(MAX_PARALLEL, thread_name_prefix="gmail")
        self.account = account()

    def search(self, query: str, limit: int = 12,
               cancelled: Callable[[], bool] = lambda: False) -> list[Email]:
        """Conversations matching a Gmail search query, newest first.

        Raises NotSignedIn when there's no usable token, and requests'
        HTTPError for other API failures.
        """
        started = time.monotonic()
        # Ask for extra ids: several may belong to the same thread.
        listing = self.session.get(f"{API}/messages", q=query, maxResults=limit * 2,
                                   fields="messages(id,threadId)")
        # No matches: with a fields filter, Gmail answers with an empty body.
        refs = listing.json().get("messages", []) if listing.content.strip() else []
        # Keep only the first (newest) message id of each thread before fetching.
        seen, ids = set(), []
        for ref in refs:
            if ref["threadId"] not in seen:
                seen.add(ref["threadId"])
                ids.append(ref["id"])
        ids = ids[:limit]
        if cancelled() or not ids:
            return []
        listed = time.monotonic()

        def fetch(message_id: str) -> Email | None:
            if cancelled():
                return None
            raw = self.session.get(f"{API}/messages/{message_id}", format="metadata",
                                   metadataHeaders=["From", "Subject", "Date"],
                                   fields=METADATA_FIELDS).json()
            return parse_message(raw)

        emails = [e for e in self._pool.map(fetch, ids) if e is not None]
        log.debug("gmail %r: %d results, list %.0f ms, metadata %.0f ms", query, len(emails),
                  (listed - started) * 1000, (time.monotonic() - listed) * 1000)
        return [] if cancelled() else newest_per_thread(emails)

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        self.session.close()
