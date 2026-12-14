"""Google Tasks: add tasks from the launcher.

  t buy milk                      -> Add Task “buy milk” to your first list
  t buy milk due:fri list:work    -> with a due date, in the "Work" list
  t buy milk  (Tab)               -> the side panel, to fill in notes, date and list

Searching existing tasks comes later.
"""

import logging
import threading
from datetime import date

from teletraan.cloud.google_auth import NotSignedIn
from teletraan.cloud.tasks import Tasks
from teletraan.search.params import CHOICE, DATE, MULTILINE, Param, format_date
from teletraan.search.provider import Provider
from teletraan.search.types import Command, Feedback, Section

log = logging.getLogger(__name__)

ICON = "task-new|checkbox-checked-symbolic|emblem-default"
LISTS_MAX_AGE_S = 60  # refetch the lists at most this often when the window opens


class TasksProvider(Provider):
    name = "tasks"
    title = "Tasks"
    section = Section.CLOUD
    keywords = ("t", "tasks")
    placeholder = "New task…   due:fri  list:work  (Tab for more)"

    def __init__(self, tasks: Tasks | None = None):
        self._tasks = tasks

    def start(self) -> None:
        if self._tasks is None:
            self._tasks = Tasks()
        self._refresh_lists_soon()

    def on_show(self) -> None:
        self._refresh_lists_soon()

    def _refresh_lists_soon(self) -> None:
        def refresh():
            try:
                self._tasks.refresh_lists(max_age=LISTS_MAX_AGE_S)
            except NotSignedIn:
                pass
            except Exception:
                log.warning("couldn't fetch task lists", exc_info=True)

        threading.Thread(target=refresh, name="tasks-lists", daemon=True).start()

    def commands(self):
        return [Command(
            "add", "Add Task", self._add,
            subtitle="Google Tasks",
            keywords=("todo", "task", "reminder", "remind me", "new task"),
            icon=ICON,
            params=(
                Param("title", "Title", required=True, placeholder="What needs doing"),
                Param("due", "Due", DATE, aliases=("date", "d"),
                      placeholder="fri, tomorrow, 12/25, dec 25"),
                Param("list", "List", CHOICE, aliases=("l",), choices=self._list_choices),
                Param("notes", "Notes", MULTILINE, aliases=("note", "n")),
            ),
            input="title",
            background=True,
        )]

    def _list_choices(self) -> list[tuple[str, str]]:
        return [(l.id, l.title) for l in self._tasks.lists()] if self._tasks else []

    def _add(self, values: dict) -> Feedback:
        """Runs on a worker thread (background=True)."""
        if not self._tasks.can_write():
            return Feedback("Teletraan can't add tasks yet: run `teletraan google login` "
                            "to allow it", error=True)
        try:
            task = self._tasks.add(values["title"], values.get("list"), values.get("due"),
                                   values.get("notes", ""))
        except NotSignedIn as e:
            return Feedback(str(e), error=True)
        where = self._tasks.list_title(task.list_id)
        due = f", due {format_date(task.due, date.today())}" if task.due else ""
        return Feedback(f"Added “{task.title}” to {where}{due}")
