from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

from teletraan.search.params import Param, Resolved


class Section(str, Enum):
    """Where a result is shown: local results as a list, cloud results as a grid below."""

    LOCAL = "local"
    CLOUD = "cloud"


@dataclass(slots=True)
class Action:
    id: str          # passed back to Provider.run
    title: str       # shown in the footer / action panel
    shortcut: str = ""


@dataclass(slots=True)
class Feedback:
    """What a command or action reports back, shown briefly in the window."""

    message: str
    error: bool = False  # errors keep the window open so you can read them


@dataclass(slots=True)
class Command:
    """A standalone action you find by typing, e.g. "Next Track" or "Format JSON".

    Providers list these in `Provider.commands()`; the engine does the matching
    (title, keywords, and "<provider title> <command title>"), so "skip",
    "next tr" and "media next" can all find the same command.
    """

    id: str                                   # unique within the provider, e.g. "next"
    title: str
    # No params: run(). With params: run(values), values keyed by Param.name.
    run: Callable[..., "Feedback | None"]
    subtitle: str = ""
    keywords: tuple[str, ...] = ()
    icon: str = "system-run"
    params: tuple[Param, ...] = ()
    input: str = ""          # the param that gets the free text ("buy milk"), if any
    background: bool = False # run on a worker thread (network calls); else the main thread

    @property
    def needs_input(self) -> bool:
        return bool(self.params)


@dataclass(slots=True)
class Invocation:
    """A command with parameter values, as shown in a scope and the side panel."""

    command: Command
    provider: str
    resolved: Resolved


@dataclass(slots=True)
class Result:
    id: str          # stable across searches, e.g. "app:firefox.desktop"; frecency keys on it
    title: str
    subtitle: str
    icon: str        # icon-theme names joined by "|", or an absolute image path
    kind: str        # short label shown on the right: "Application", "Folder", ...
    provider: str    # name of the Provider that produced it
    score: float     # 0-100 match quality; the engine adds frecency on top
    section: Section = Section.LOCAL
    payload: Any = None  # provider-private data needed to run actions


@dataclass(slots=True)
class SearchUpdate:
    generation: int  # which query this answers; stale generations are dropped
    section: Section
    results: list[Result]
    slow: bool = False  # from a delayed/network source; the UI counts these to show "Searching…"
