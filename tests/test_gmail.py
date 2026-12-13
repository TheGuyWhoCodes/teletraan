from datetime import datetime, timezone

from teletraan.cloud.gmail import API, Gmail, newest_per_thread, parse_message


def raw(id_, thread, subject="Hi", sender="Alice Smith <alice@example.com>", ms=1_700_000_000_000,
        labels=("INBOX",), snippet="Tom&#39;s notes"):
    headers = [{"name": "From", "value": sender}, {"name": "Subject", "value": subject}]
    return {"id": id_, "threadId": thread, "snippet": snippet, "labelIds": list(labels),
            "internalDate": str(ms), "payload": {"headers": headers}}


class FakeResponse:
    def __init__(self, data):
        self.data = data

        self.content = b"" if data is None else b"{...}"

    def json(self):
        return self.data


class FakeSession:
    """Answers messages.list and messages.get from a dict of raw messages."""

    def __init__(self, messages):
        self.messages = messages          # in Gmail's order: newest first
        self.calls = []

    def get(self, url, **params):
        self.calls.append((url, params))
        if url == f"{API}/messages":
            refs = [{"id": m["id"], "threadId": m["threadId"]} for m in self.messages]
            # Like Gmail with a fields filter: no matches means an empty body.
            return FakeResponse({"messages": refs[: params["maxResults"]]} if refs else None)
        message_id = url.rsplit("/", 1)[1]
        return FakeResponse(next(m for m in self.messages if m["id"] == message_id))

    def close(self):
        pass


def test_parse_message():
    e = parse_message(raw("m1", "t1", labels=("INBOX", "UNREAD")))
    assert (e.subject, e.sender, e.sender_address) == ("Hi", "Alice Smith", "alice@example.com")
    assert e.snippet == "Tom's notes"
    assert e.unread and not e.starred
    assert e.date == datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)


def test_parse_message_missing_headers():
    e = parse_message({"id": "m1", "payload": {"headers": [{"name": "From", "value": "bob@example.com"}]}})
    assert e.subject == "(no subject)"
    assert e.sender == "bob@example.com"   # no display name: fall back to the address
    assert e.thread_id == "m1"


def test_url_targets_the_account():
    e = parse_message(raw("m1", "t1"))
    assert e.url() == "https://mail.google.com/mail/#all/t1"
    assert e.url("me@example.com") == "https://mail.google.com/mail/?authuser=me%40example.com#all/t1"


def test_newest_per_thread():
    old = parse_message(raw("a", "t1", ms=1000))
    new = parse_message(raw("b", "t1", ms=3000))
    other = parse_message(raw("c", "t2", ms=2000))
    assert [e.id for e in newest_per_thread([old, other, new])] == ["b", "c"]


def test_search_folds_threads_and_only_fetches_one_message_per_thread():
    session = FakeSession([raw("m3", "t1", ms=3000), raw("m2", "t2", ms=2000), raw("m1", "t1", ms=1000)])
    gmail = Gmail(session)
    try:
        emails = gmail.search("hello", limit=5)
    finally:
        gmail.close()
    assert [e.id for e in emails] == ["m3", "m2"]
    fetched = [url.rsplit("/", 1)[1] for url, _ in session.calls[1:]]
    assert sorted(fetched) == ["m2", "m3"]
    assert session.calls[0][1]["q"] == "hello"


def test_search_respects_limit_and_cancel():
    session = FakeSession([raw(f"m{i}", f"t{i}", ms=i) for i in range(10)])
    gmail = Gmail(session)
    try:
        assert len(gmail.search("x", limit=3)) == 3
        session.calls.clear()
        assert gmail.search("x", cancelled=lambda: True) == []
        assert len(session.calls) == 1   # listed, then stopped before fetching anything
    finally:
        gmail.close()


def test_no_matches():
    gmail = Gmail(FakeSession([]))
    try:
        assert gmail.search("nothing") == []
    finally:
        gmail.close()
