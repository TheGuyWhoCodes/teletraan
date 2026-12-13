import time
from datetime import datetime, timezone

from teletraan.cloud.gmail import Email
from teletraan.cloud.google_auth import NotSignedIn
from teletraan.providers.gmail import GmailProvider, short_date
from teletraan.search.engine import SearchEngine
from teletraan.search.frecency import Frecency
from teletraan.search.provider import Provider
from teletraan.search.types import Result, Section


def email(thread, unread=False, ms=1_700_000_000_000):
    return Email(id=thread, thread_id=thread, subject=f"Subject {thread}", sender="Alice",
                 sender_address="alice@example.com",
                 date=datetime.fromtimestamp(ms / 1000, tz=timezone.utc), snippet="",
                 labels=frozenset({"UNREAD"} if unread else set()))


class FakeGmail:
    def __init__(self, emails=(), error=None):
        self.emails, self.error, self.account = list(emails), error, None
        self.queries = []

    def search(self, query, limit, cancelled):
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.emails[:limit]


def provider_with(gmail) -> GmailProvider:
    p = GmailProvider()
    p._gmail = gmail
    return p


def test_short_date():
    now = datetime(2026, 12, 12, 15, 0).astimezone()
    assert short_date(now.replace(hour=9, minute=5), now) == "09:05"
    assert short_date(now.replace(month=3, day=4), now) == "Mar 4"
    assert short_date(now.replace(year=2024, month=3, day=1), now) == "2024-03-01"


def test_results_keep_gmail_order_and_mark_unread():
    p = provider_with(FakeGmail([email("t1", unread=True), email("t2")]))
    results = p.search("  hello ", lambda: False)
    assert [r.id for r in results] == ["gmail:t1", "gmail:t2"]
    assert results[0].score > results[1].score
    assert results[0].subtitle.startswith("● Alice · ")
    assert not results[1].subtitle.startswith("●")
    assert all(r.section is Section.CLOUD for r in results)
    assert p._gmail.queries == ["hello"]


def test_not_signed_in_becomes_a_card():
    p = provider_with(FakeGmail(error=NotSignedIn("no token")))
    [card] = p.search("hello", lambda: False)
    assert card.title == "Sign in to Gmail" and card.payload is None
    assert [a.id for a in p.actions(card)] == ["copy_login"]


def test_api_failure_becomes_a_card():
    p = provider_with(FakeGmail(error=RuntimeError("boom")))
    [card] = p.search("hello", lambda: False)
    assert card.title == "Gmail search failed" and "boom" in card.subtitle


# ---------------------------------------------------------------- engine: delay and min_query


class SlowCloud(Provider):
    name = "slowcloud"
    section = Section.CLOUD
    min_query = 3
    delay = 0.1

    def __init__(self):
        self.searched = []

    def search(self, query, cancelled):
        self.searched.append(query)
        return [Result(id=query, title=query, subtitle="", icon="", kind="X",
                       provider=self.name, score=50, section=Section.CLOUD)]


def make_engine(tmp_path, provider):
    engine = SearchEngine([provider], Frecency(tmp_path / "f.db"))
    updates = []
    engine.updated.connect(updates.append)
    return engine, updates


def wait_for(cond, timeout=2.0):
    """Wait, delivering signals queued from worker threads (as the real app's loop does)."""
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    end = time.monotonic() + timeout
    while time.monotonic() < end and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


def test_short_queries_skip_cloud(tmp_path):
    cloud = SlowCloud()
    engine, updates = make_engine(tmp_path, cloud)
    try:
        assert engine.search("ab") == 0
        assert any(u.section is Section.CLOUD and u.results == [] for u in updates)
        time.sleep(0.2)
        assert cloud.searched == []
    finally:
        engine.shutdown()


def test_typing_fast_only_searches_the_last_query(tmp_path):
    cloud = SlowCloud()
    engine, updates = make_engine(tmp_path, cloud)
    try:
        for q in ("hel", "hell", "hello"):
            assert engine.search(q) == 1
            time.sleep(0.02)  # faster than the provider's 0.1 s delay
        def cloud_updates():
            return [u for u in updates if u.section is Section.CLOUD]

        assert wait_for(lambda: cloud_updates())
        wait_for(lambda: False, timeout=0.15)  # give stale searches a chance to (wrongly) run
        assert cloud.searched == ["hello"]
        assert [[r.id for r in u.results] for u in cloud_updates()] == [["hello"]]
    finally:
        engine.shutdown()
