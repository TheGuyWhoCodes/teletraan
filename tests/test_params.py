from datetime import date

import pytest

from teletraan.search.params import (CHOICE, DATE, Param, format_date, match_choice, parse_date,
                                     resolve, split_inline)

TODAY = date(2026, 12, 13)  # a Sunday

PARAMS = (
    Param("title", "Title", required=True),
    Param("due", "Due", DATE, aliases=("date", "d")),
    Param("list", "List", CHOICE, aliases=("l",), choices=lambda: [("a", "My Tasks"), ("b", "Work")]),
    Param("notes", "Notes", aliases=("n",)),
)


@pytest.mark.parametrize("text, expected", [
    ("today", date(2026, 12, 13)),
    ("tom", date(2026, 12, 14)),
    ("tomorrow", date(2026, 12, 14)),
    ("fri", date(2026, 12, 18)),
    ("Friday", date(2026, 12, 18)),
    ("sun", date(2026, 12, 13)),          # today is Sunday
    ("next week", date(2026, 12, 20)),
    ("+3", date(2026, 12, 16)),
    ("3d", date(2026, 12, 16)),
    ("+2w", date(2026, 12, 27)),
    ("12/25", date(2026, 12, 25)),
    ("1/5", date(2027, 1, 5)),             # already passed this year: next year
    ("12/25/26", date(2026, 12, 25)),
    ("12/25/2027", date(2027, 12, 25)),
    ("2027-03-01", date(2027, 3, 1)),
    ("dec 25", date(2026, 12, 25)),
    ("25 dec", date(2026, 12, 25)),
    ("Dec 25, 2027", date(2027, 12, 25)),
])
def test_parse_date(text, expected):
    assert parse_date(text, TODAY) == expected


@pytest.mark.parametrize("text", ["3", "zz", "fr", "13/40", "2026-02-30", "decx 5"])
def test_parse_date_rejects(text):
    assert parse_date(text, TODAY) is None


def test_format_date():
    assert format_date(TODAY, TODAY) == "Today"
    assert format_date(date(2026, 12, 14), TODAY) == "Tomorrow"
    assert format_date(date(2026, 12, 18), TODAY) == "Fri, Dec 18"
    assert format_date(date(2027, 1, 5), TODAY) == "Tue, Jan 5, 2027"


def test_split_inline_known_names_and_aliases():
    free, raw = split_inline("buy milk date:12/25/26 l:wo", PARAMS)
    assert free == "buy milk"
    assert raw == {"due": "12/25/26", "list": "wo"}


def test_split_inline_leaves_unknown_names_alone():
    free, raw = split_inline("is:unread http://x.com due:fri", PARAMS)
    assert free == "is:unread http://x.com"
    assert raw == {"due": "fri"}


def test_split_inline_quotes_and_multiword_dates():
    free, raw = split_inline('call mum notes:"about the trip" due:dec 25 soon', PARAMS)
    assert free == "call mum soon"
    assert raw == {"notes": "about the trip", "due": "dec 25"}
    assert split_inline("x due:next week", PARAMS)[1] == {"due": "next week"}


def test_split_inline_unfinished_quote_while_typing():
    assert split_inline('x notes:"half typed', PARAMS) == ("x", {"notes": "half typed"})


def test_resolve_converts_and_defaults():
    r = resolve(PARAMS, {"title": "buy milk", "due": "fri"}, TODAY)
    assert r.values == {"title": "buy milk", "due": date(2026, 12, 18), "list": "a"}
    assert r.display["due"] == "Fri, Dec 18" and r.display["list"] == "My Tasks"
    assert r.errors == {}
    assert r.missing(PARAMS) == []


def test_resolve_errors_and_missing():
    r = resolve(PARAMS, {"due": "someday", "list": "nope"}, TODAY)
    assert set(r.errors) == {"due", "list"}
    assert [p.name for p in r.missing(PARAMS)] == ["title"]


def test_match_choice_order():
    options = [("1", "Work stuff"), ("2", "Work"), ("3", "Homework")]
    assert match_choice("work", options) == ("2", "Work")        # exact first
    assert match_choice("wo", options) == ("1", "Work stuff")    # then prefix
    assert match_choice("home", options) == ("3", "Homework")
    assert match_choice("mew", options) == ("3", "Homework")     # then substring
    assert match_choice("zzz", options) is None
