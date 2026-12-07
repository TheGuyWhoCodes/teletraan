"""How well a query matches a name. All inputs must already be lowercase.

Scores are 0-100 and are comparable across providers:

    100  exact name                 "firefox"  -> "firefox"
     97  exact name minus extension "notes"    -> "notes.md"
    ~92  prefix                     "fire"     -> "firefox"
    ~85  start of a word            "fox"      -> "fire fox", "my-fox.txt"
    ~74  anywhere in the name       "efo"      -> "firefox"
    ~68  every word somewhere       "tele sum" -> "summary of teletraan"
     82  initials                   "vsc"      -> "visual studio code"
    ~55  letters in order           "spt"      -> "spotify"

The longer the name is beyond the query, the lower the score, so shorter
and closer names win ties.

Above all of these sits RECOGNIZED (110): the provider understood the query
itself (pasted JSON, a calculation, a URL), so its result should come first.
"""

import re

RECOGNIZED = 110.0

_BOUNDARY = frozenset(" -_./()[]{},+")
_WORD_SPLIT = re.compile(r"[\s\-_.]+")


def _length_penalty(query: str, name: str, per_char: float = 0.15) -> float:
    return max(0, min(len(name) - len(query), 40)) * per_char


def score_name(query: str, name: str) -> float:
    """Substring-style matches. 0 means no match of this kind."""
    if not query:
        return 0.0
    if name == query:
        return 100.0
    if "." in name[1:] and name.rsplit(".", 1)[0] == query:
        return 97.0
    penalty = _length_penalty(query, name)
    if name.startswith(query):
        return 92.0 - penalty
    i = name.find(query)
    if i > 0:
        return (85.0 if name[i - 1] in _BOUNDARY else 74.0) - penalty
    words = query.split()
    if len(words) > 1 and all(w in name for w in words):
        return 68.0 - penalty
    return 0.0


def abbreviation_score(query: str, name: str) -> float:
    """Initials and in-order letters. Too loose for 100k file names; fine for apps."""
    if len(query) < 2 or " " in query:
        return 0.0
    words = [w for w in _WORD_SPLIT.split(name) if w]
    if len(words) > 1:
        initials = "".join(w[0] for w in words)
        if initials == query:
            return 82.0
        if initials.startswith(query):
            return 76.0
    remaining = iter(name)
    if all(ch in remaining for ch in query):  # consumes the iterator: letters in order
        return 55.0 - _length_penalty(query, name, 0.2)
    return 0.0


def best_score(query: str, name: str) -> float:
    return score_name(query, name) or abbreviation_score(query, name)


def command_score(query: str, title: str, keywords: tuple[str, ...], provider_title: str) -> float:
    """Match a command by its title, its keywords, or "<provider> <title>"."""
    title = title.lower()
    score = best_score(query, title)
    for kw in keywords:
        score = max(score, 0.95 * score_name(query, kw.lower()))
    if provider_title:
        score = max(score, score_name(query, f"{provider_title.lower()} {title}"))
    return score
