"""Command parameters, typed inline or filled in the side panel.

A command that takes input declares Params. Inside its scope, the query is
split into free text (which goes to the command's `input` param) and
`name:value` pairs for the others:

    t buy milk due:fri list:work        ->  title="buy milk", due=<Fri>, list="Work"
    t call mum "notes:about the trip"   ->  quotes allow spaces: notes:"about the trip"

Only known names (and their aliases) are treated as parameters, so text like
"is:unread" or "http://x" stays part of the free text.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable

TEXT, MULTILINE, DATE, CHOICE = "text", "multiline", "date", "choice"


@dataclass(frozen=True, slots=True)
class Param:
    name: str
    title: str
    kind: str = TEXT
    aliases: tuple[str, ...] = ()
    required: bool = False
    placeholder: str = ""
    # For CHOICE: the options as (value, label). Called on the main thread or a
    # search worker, so return a cached list, don't fetch.
    choices: Callable[[], list[tuple[str, str]]] | None = None

    def names(self) -> tuple[str, ...]:
        return (self.name, *self.aliases)


@dataclass(slots=True)
class Resolved:
    """Parameter values for one invocation of a command."""

    raw: dict[str, str] = field(default_factory=dict)       # text as typed, per param
    values: dict[str, Any] = field(default_factory=dict)    # converted (date, choice value, ...)
    display: dict[str, str] = field(default_factory=dict)   # human version ("Thu, Dec 25")
    errors: dict[str, str] = field(default_factory=dict)

    def missing(self, params: tuple[Param, ...]) -> list[Param]:
        return [p for p in params if p.required and not self.values.get(p.name)]


_TOKEN = re.compile(r"""(?<!\S)([A-Za-z]+):(?:"([^"]*)"?|'([^']*)'?|(\S*))""")


def split_inline(text: str, params: tuple[Param, ...]) -> tuple[str, dict[str, str]]:
    """Separate `name:value` pairs (for known params) from the free text."""
    lookup = {n.lower(): p for p in params for n in p.names()}
    raw: dict[str, str] = {}
    kept: list[str] = []
    pos = 0
    for m in _TOKEN.finditer(text):
        if m.start() < pos:
            continue  # swallowed by the previous value (a multi-word date)
        param = lookup.get(m.group(1).lower())
        if param is None:
            continue
        kept.append(text[pos:m.start()])
        value = next((g for g in m.groups()[1:] if g is not None), "")
        end = m.end()
        if param.kind == DATE and m.group(4) is not None:
            value, end = _extend_date(text, value, end)
        raw[param.name] = value
        pos = end
    kept.append(text[pos:])
    free = " ".join("".join(kept).split())
    return free, raw


def _extend_date(text: str, value: str, end: int) -> tuple[str, int]:
    """Unquoted dates may span words: due:dec 25, due:next week, due:dec 25 2027."""
    today = date.today()
    best = (value, end) if parse_date(value, today) else None
    words = list(re.finditer(r"\S+", text[end:]))[:2]
    for i in range(len(words)):
        candidate = value + " " + " ".join(w.group() for w in words[: i + 1])
        if parse_date(candidate, today):
            best = (candidate, end + words[i].end())
    return best or (value, end)


def resolve(params: tuple[Param, ...], raw: dict[str, str], today: date | None = None) -> Resolved:
    """Convert raw text to values, with a display string or an error for each."""
    out = Resolved(raw=dict(raw))
    today = today or date.today()
    for p in params:
        text = raw.get(p.name, "").strip()
        if not text:
            if p.kind == CHOICE and p.choices and (options := p.choices()):
                out.values[p.name], out.display[p.name] = options[0]   # default: first option
            continue
        if p.kind == DATE:
            when = parse_date(text, today)
            if when is None:
                out.errors[p.name] = f"Can't read “{text}” as a date"
            else:
                out.values[p.name], out.display[p.name] = when, format_date(when, today)
        elif p.kind == CHOICE:
            match = match_choice(text, p.choices() if p.choices else [])
            if match is None:
                out.errors[p.name] = f"No {p.title.lower()} matches “{text}”"
            else:
                out.values[p.name], out.display[p.name] = match
        else:
            out.values[p.name] = out.display[p.name] = text
    return out


def match_choice(text: str, options: list[tuple[str, str]]) -> tuple[str, str] | None:
    """Exact label, then label prefix, then substring (case-insensitive)."""
    t = text.lower()
    for test in (lambda label: label == t, lambda label: label.startswith(t), lambda label: t in label):
        for value, label in options:
            if test(label.lower()):
                return value, label
    return None


# ------------------------------------------------------------------ dates

_WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august",
                "september", "october", "november", "december"]


def parse_date(text: str, today: date) -> date | None:
    """today, tomorrow, fri, next week, +3, +3d, +2w, 12/25, 12/25/26, 2026-12-25, dec 25, 25 dec."""
    t = " ".join(text.lower().replace(",", " ").split())
    if t in ("today", "tod"):
        return today
    if t in ("tomorrow", "tom", "tmr", "tmrw"):
        return today + timedelta(days=1)
    if t == "next week":
        return today + timedelta(days=7)
    if _is_weekday_word(t):
        ahead = (_WEEKDAYS.index(t[:3]) - today.weekday()) % 7
        return today + timedelta(days=ahead)   # "fri" on a Friday means today
    if m := re.fullmatch(r"\+?(\d{1,3})\s*([dw]?)", t):
        if t[0] == "+" or m.group(2):          # a bare "3" is ambiguous: not a date
            n = int(m.group(1))
            return today + timedelta(days=n * (7 if m.group(2) == "w" else 1))
        return None
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t):
        return _safe(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2}|\d{4}))?", t):
        return _with_year(int(m.group(1)), int(m.group(2)), m.group(3), today)
    if m := re.fullmatch(r"([a-z]{3,9})\s*(\d{1,2})(?:\s+(\d{4}))?", t) or \
            re.fullmatch(r"(\d{1,2})\s*([a-z]{3,9})(?:\s+(\d{4}))?", t):
        a, b, year = m.groups()
        month_word, day = (a, b) if a.isalpha() else (b, a)
        month = next((i for i, full in enumerate(_MONTH_NAMES, 1) if full.startswith(month_word)), None)
        if month:   # "dec", "decem", "december" (not "decx")
            return _with_year(month, int(day), year, today)
    return None


def _is_weekday_word(t: str) -> bool:
    """'fri', 'frid', 'friday' (at least the 3-letter abbreviation)."""
    full = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    return len(t) >= 3 and any(f.startswith(t) for f in full)


def _with_year(month: int, day: int, year: str | None, today: date) -> date | None:
    if year:
        y = int(year)
        return _safe(y + 2000 if y < 100 else y, month, day)
    when = _safe(today.year, month, day)
    if when and when < today:   # "1/5" in December means next January
        when = _safe(today.year + 1, month, day)
    return when


def _safe(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def format_date(when: date, today: date) -> str:
    delta = (when - today).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    label = f"{when:%a}, {when:%b} {when.day}"
    return label if when.year == today.year else f"{label}, {when.year}"
