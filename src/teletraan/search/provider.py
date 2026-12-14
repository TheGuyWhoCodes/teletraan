from typing import Callable

from teletraan.search.types import Action, Command, Feedback, Result, Section


class Provider:
    """One source of results and/or commands: apps, files, JSON tools, Drive, ...

    A provider can offer either or both of:
      * search(): results for a query (files, notes, emails, ...)
      * commands(): standalone actions found by name ("Format JSON")

    `search` and `commands` run on worker threads and must not touch Qt.
    `run` and Command.run run on the main thread when the user picks something.
    """

    name: str = "provider"
    title: str = ""        # human name, also matched for commands ("JSON" -> "json format")
    section: Section = Section.LOCAL
    weight: float = 0.0    # added to every result's score, to nudge a whole source
    min_query: int = 1     # shorter queries skip this provider (no API call for "a")
    delay: float = 0.0     # seconds of no typing before searching (cloud APIs: ~0.25)
    # Typing one of these then a space searches only this provider ("t buy milk").
    # Overridable in config.toml under [keywords].
    keywords: tuple[str, ...] = ()
    placeholder: str = ""  # search box hint inside this provider's scope

    def start(self) -> None:
        """Called once when the daemon starts (begin indexing, connect, ...)."""

    def stop(self) -> None:
        """Called once when the daemon exits."""

    def on_show(self) -> None:
        """Called on the main thread each time the window is shown. Keep it cheap."""

    def search(self, query: str, cancelled: Callable[[], bool]) -> list[Result]:
        """Return matches for `query`. Check `cancelled()` during long work and bail out.

        Scores are 0-100 (see search/matching.py). Use matching.RECOGNIZED when the
        query itself is something you handle (pasted JSON, a math expression, a URL).
        """
        return []

    @property
    def searches(self) -> bool:
        """False for command-only providers (they don't override search)."""
        return type(self).search is not Provider.search

    def commands(self) -> list[Command]:
        """Commands available right now. Called on every search: keep it cheap.

        Return different commands as state changes (Play vs Pause), or none when
        they don't apply (no media player running).
        """
        return []

    def actions(self, result: Result) -> list[Action]:
        """Actions for a result. The first is primary (Enter), the second secondary (Ctrl+Enter)."""
        return [Action("open", "Open", "Enter")]

    def run(self, result: Result, action_id: str) -> Feedback | None:
        """Perform an action on a result from search(). Commands run themselves."""
        return None
