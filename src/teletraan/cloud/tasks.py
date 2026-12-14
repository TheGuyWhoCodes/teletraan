"""Google Tasks: task lists and adding tasks.

The Tasks API has no search, and stores due dates without a time of day
(it keeps the date and drops the rest), so `due` is a date.
"""

import logging
import threading
import time
from dataclasses import dataclass
from datetime import date

from teletraan.cloud.google_auth import GoogleSession

log = logging.getLogger(__name__)

API = "https://tasks.googleapis.com/tasks/v1"
WRITE_SCOPE = "https://www.googleapis.com/auth/tasks"


@dataclass(frozen=True)
class TaskList:
    id: str
    title: str


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    list_id: str
    due: date | None
    notes: str
    url: str


class Tasks:
    def __init__(self, session: GoogleSession | None = None):
        self.session = session or GoogleSession()
        self._lists: list[TaskList] = []
        self._lists_at = 0.0
        self._lock = threading.Lock()

    def can_write(self) -> bool:
        return self.session.has_scope(WRITE_SCOPE)

    def lists(self) -> list[TaskList]:
        """The last fetched lists (no network). Call refresh_lists() to update."""
        return self._lists

    def refresh_lists(self, max_age: float = 0.0) -> list[TaskList]:
        """Fetch the task lists unless the copy we have is younger than `max_age` seconds."""
        with self._lock:
            if self._lists and time.monotonic() - self._lists_at < max_age:
                return self._lists
            items = self.session.get(f"{API}/users/@me/lists", maxResults=100).json().get("items", [])
            self._lists = [TaskList(i["id"], i.get("title") or "Untitled") for i in items]
            self._lists_at = time.monotonic()
            return self._lists

    def add(self, title: str, list_id: str | None = None, due: date | None = None,
            notes: str = "") -> Task:
        if list_id is None:
            lists = self._lists or self.refresh_lists()
            if not lists:
                raise RuntimeError("You have no task lists")
            list_id = lists[0].id
        body = {"title": title}
        if notes:
            body["notes"] = notes
        if due:
            body["due"] = f"{due.isoformat()}T00:00:00.000Z"   # the API ignores the time
        raw = self.session.request("POST", f"{API}/lists/{list_id}/tasks", json=body).json()
        return parse_task(raw, list_id)

    def list_title(self, list_id: str) -> str:
        return next((l.title for l in self._lists if l.id == list_id), "your list")


def parse_task(raw: dict, list_id: str) -> Task:
    due = raw.get("due")
    return Task(
        id=raw["id"], title=raw.get("title", ""), list_id=list_id,
        due=date.fromisoformat(due[:10]) if due else None,
        notes=raw.get("notes", ""), url=raw.get("webViewLink", ""),
    )
