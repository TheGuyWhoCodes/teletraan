"""Runs each query against every provider and delivers ranked results.

Every keystroke starts a new "generation". Work for older generations is
cancelled (providers can check `cancelled()`) and anything they still return
is dropped, so results never flicker back to an older query.

Old results stay on screen until the new query's results arrive (no flicker):
the first update for a new generation replaces a section, later ones append.

Local providers are searched together and delivered as one ranked list.
Cloud providers are searched separately so each can arrive as soon as it
answers, without waiting for the slowest one.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from teletraan.search.frecency import Frecency
from teletraan.search.matching import command_score
from teletraan.search.provider import Provider
from teletraan.search.types import Result, SearchUpdate, Section

log = logging.getLogger(__name__)

LOCAL_LIMIT = 40
CLOUD_LIMIT = 12
MAX_COMMAND_QUERY = 100  # longer queries are pasted content, not command names

# At an equally good match, commands beat apps beat files ("settings": the
# Settings app before a settings/ folder).
KIND_WEIGHT = {"Command": 8.0, "Application": 6.0}


def match_commands(query: str, provider: Provider) -> list[Result]:
    """Turn a provider's matching commands into Results."""
    q = query.strip().lower()
    if not q or len(q) > MAX_COMMAND_QUERY:
        return []
    results = []
    for cmd in provider.commands():
        score = command_score(q, cmd.title, cmd.keywords, provider.title)
        if score > 0:
            results.append(Result(
                id=f"cmd:{provider.name}.{cmd.id}", title=cmd.title,
                subtitle=cmd.subtitle or provider.title, icon=cmd.icon, kind="Command",
                provider=provider.name, score=score, payload=cmd,
            ))
    return results


class SearchEngine(QObject):
    # Emitted from worker threads; Qt queues it onto the main thread.
    updated = Signal(object)  # SearchUpdate

    def __init__(self, providers: list[Provider], frecency: Frecency):
        super().__init__()
        self.providers = {p.name: p for p in providers}
        self._frecency = frecency
        self._pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="search")
        self.generation = 0

    def search(self, query: str) -> int:
        """Start searching. Returns how many cloud updates to expect for this query."""
        self.generation += 1
        gen = self.generation
        stripped = query.strip()
        if not stripped:
            for section in Section:
                self.updated.emit(SearchUpdate(gen, section, []))
            return 0
        local = [p for p in self.providers.values()
                 if p.section is Section.LOCAL and len(stripped) >= p.min_query]
        self._pool.submit(self._search_local, gen, query, local)
        cloud = [p for p in self.providers.values()
                 if p.section is Section.CLOUD and len(stripped) >= p.min_query]
        if not cloud:
            self.updated.emit(SearchUpdate(gen, Section.CLOUD, []))
        for provider in cloud:
            self._pool.submit(self._search_cloud, gen, query, provider)
        return len(cloud)

    def shutdown(self) -> None:
        self.generation += 1  # cancels everything in flight
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ------------------------------------------------------------------ workers

    def _search_local(self, gen: int, query: str, providers: list[Provider]) -> None:
        def cancelled() -> bool:
            return gen != self.generation

        results: list[Result] = []
        for provider in providers:
            if cancelled():
                return
            results.extend(self._safe_search(provider, query, cancelled))
        # Commands always go in the local list, whichever section their provider is in.
        for provider in self.providers.values():
            try:
                results.extend(match_commands(query, provider))
            except Exception:
                log.exception("commands of %r failed", provider.name)
        if not cancelled():
            ranked = self._rank(query, results)[:LOCAL_LIMIT]
            self.updated.emit(SearchUpdate(gen, Section.LOCAL, ranked))

    def _search_cloud(self, gen: int, query: str, provider: Provider) -> None:
        def cancelled() -> bool:
            return gen != self.generation

        # Wait for a pause in typing so every keystroke doesn't cost an API call.
        deadline = time.monotonic() + provider.delay
        while time.monotonic() < deadline:
            if cancelled():
                return
            time.sleep(0.02)
        results = self._safe_search(provider, query, cancelled)
        if not cancelled():
            # Emit even when empty: the first answer for a new query clears old cards.
            ranked = self._rank(query, results)[:CLOUD_LIMIT]
            self.updated.emit(SearchUpdate(gen, Section.CLOUD, ranked))

    def _safe_search(self, provider: Provider, query: str, cancelled) -> list[Result]:
        try:
            return provider.search(query, cancelled)
        except Exception:
            log.exception("provider %r failed for %r", provider.name, query)
            return []

    def _rank(self, query: str, results: list[Result]) -> list[Result]:
        for r in results:
            r.score += (self.providers[r.provider].weight + KIND_WEIGHT.get(r.kind, 0.0)
                        + self._frecency.bonus(query, r.id))
        return sorted(results, key=lambda r: (-r.score, len(r.title), r.title))
