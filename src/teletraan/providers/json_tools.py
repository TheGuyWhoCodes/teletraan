"""JSON tools: format, minify, sort keys, validate, and repair common mistakes.

Two ways in:
  * Paste JSON into the search box. The provider recognises it and its rows go
    to the top: Format / Minify / Sort Keys, or the exact error if it's invalid.
  * Commands that work on the clipboard: type "format json", "minify json",
    "validate json" (also "prettify", "beautify", "lint").

Everything copies its output to the clipboard.
"""

import ast
import json
import re
from dataclasses import dataclass, field
from typing import Any

from teletraan.search.matching import RECOGNIZED
from teletraan.search.provider import Provider
from teletraan.search.types import Action, Command, Feedback, Result

ICON = "text-x-script|text-x-generic"
MAX_REPAIR_CHARS = 1_000_000  # don't try the slower repair path on huge input
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


# --------------------------------------------------------------------------- pure functions


@dataclass
class Parsed:
    value: Any = None
    error: str = ""                                    # "" when the text parsed
    fixes: list[str] = field(default_factory=list)     # repairs that were needed

    @property
    def ok(self) -> bool:
        return not self.error


def parse_json(text: str) -> Parsed:
    """Parse JSON; if that fails, try to repair the usual mistakes."""
    try:
        return Parsed(json.loads(text))
    except json.JSONDecodeError as e:
        error = f"Line {e.lineno}, column {e.colno}: {e.msg}"
    if len(text) > MAX_REPAIR_CHARS:
        return Parsed(error=error)

    # Trailing commas: {"a": 1,}
    without_commas = _TRAILING_COMMA.sub(r"\1", text)
    if without_commas != text:
        try:
            return Parsed(json.loads(without_commas), fixes=["trailing commas"])
        except json.JSONDecodeError:
            pass

    # Python-style: single quotes, True/False/None (e.g. a printed dict).
    # literal_eval only evaluates literals, never code.
    try:
        value = ast.literal_eval(text)
        json.dumps(value)  # rejects sets, bytes, ...
        if isinstance(value, (dict, list)):
            return Parsed(value, fixes=["Python-style quotes/literals"])
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        pass
    return Parsed(error=error)


def format_json(value: Any, sort_keys: bool = False) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=sort_keys)


def minify_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def describe(value: Any) -> str:
    if isinstance(value, dict):
        return f"object, {len(value)} key{'s' * (len(value) != 1)}"
    if isinstance(value, list):
        return f"array, {len(value)} item{'s' * (len(value) != 1)}"
    return type(value).__name__


def looks_like_json(text: str) -> bool:
    text = text.lstrip()
    return text[:1] in ("{", "[")


# --------------------------------------------------------------------------- provider

OPERATIONS = {
    # op: (title, how it transforms a parsed value)
    "format": ("Format JSON", lambda v: format_json(v)),
    "minify": ("Minify JSON", minify_json),
    "sort": ("Sort Keys & Format JSON", lambda v: format_json(v, sort_keys=True)),
}


def _clipboard():
    from PySide6.QtGui import QGuiApplication

    return QGuiApplication.clipboard()


def _lines(text: str) -> str:
    n = text.count("\n") + 1
    return f"{n} line{'s' * (n != 1)}"


class JsonProvider(Provider):
    name = "json"
    title = "JSON"

    # ------------------------------------------------------------ pasted JSON

    def search(self, query, cancelled):
        if not looks_like_json(query):
            return []
        parsed = parse_json(query.strip())
        if not parsed.ok:
            return [self._row("invalid", "Invalid JSON", parsed.error, RECOGNIZED, query)]

        state = f"Repaired ({', '.join(parsed.fixes)})" if parsed.fixes else "Valid"
        summary = f"{state} · {describe(parsed.value)}"
        rows = [self._row("format", "Repair & Format JSON" if parsed.fixes else "Format JSON",
                          summary, RECOGNIZED, query)]
        rows.append(self._row("minify", "Minify JSON",
                              f"{len(query.strip()):,} → {len(minify_json(parsed.value)):,} characters",
                              RECOGNIZED - 1, query))
        if isinstance(parsed.value, dict):
            rows.append(self._row("sort", "Sort Keys & Format JSON", summary, RECOGNIZED - 2, query))
        return rows

    def _row(self, op: str, title: str, subtitle: str, score: float, text: str) -> Result:
        return Result(id=f"json:{op}", title=title, subtitle=subtitle, icon=ICON,
                      kind="JSON", provider=self.name, score=score, payload=(op, text))

    def actions(self, result):
        op, _ = result.payload
        if op == "invalid":
            return [Action("copy_error", "Copy Error", "Enter")]
        return [Action("copy", "Copy", "Enter")]

    def run(self, result, action_id):
        op, text = result.payload
        parsed = parse_json(text.strip())
        if not parsed.ok:
            _clipboard().setText(parsed.error)
            return Feedback(f"Invalid JSON: {parsed.error}", error=True)
        title, transform = OPERATIONS[op]
        output = transform(parsed.value)
        _clipboard().setText(output)
        return Feedback(f"Copied {_lines(output)} of JSON")

    # ------------------------------------------------------------ clipboard commands

    def commands(self):
        keywords = ("json", "clipboard")
        return [
            Command("format_clipboard", "Format JSON in Clipboard", lambda: self._on_clipboard("format"),
                    "Pretty-print the clipboard (2-space indent)", (*keywords, "pretty print", "prettify", "beautify"), ICON),
            Command("minify_clipboard", "Minify JSON in Clipboard", lambda: self._on_clipboard("minify"),
                    "Remove all whitespace from the clipboard's JSON", (*keywords, "compact", "compress"), ICON),
            Command("sort_clipboard", "Sort Keys of JSON in Clipboard", lambda: self._on_clipboard("sort"),
                    "Sort object keys and pretty-print", (*keywords, "sort", "order"), ICON),
            Command("validate_clipboard", "Validate JSON in Clipboard", self._validate_clipboard,
                    "Check the clipboard without changing it", (*keywords, "lint", "check", "verify"), ICON),
        ]

    def _read_clipboard(self) -> tuple[str, Feedback | None]:
        text = _clipboard().text().strip()
        if not text:
            return "", Feedback("The clipboard has no text", error=True)
        return text, None

    def _on_clipboard(self, op: str) -> Feedback:
        text, problem = self._read_clipboard()
        if problem:
            return problem
        parsed = parse_json(text)
        if not parsed.ok:
            return Feedback(f"Clipboard isn't valid JSON. {parsed.error}", error=True)
        output = OPERATIONS[op][1](parsed.value)
        _clipboard().setText(output)
        repaired = f" (repaired {', '.join(parsed.fixes)})" if parsed.fixes else ""
        return Feedback(f"Clipboard JSON {'minified' if op == 'minify' else 'formatted'}{repaired}")

    def _validate_clipboard(self) -> Feedback:
        text, problem = self._read_clipboard()
        if problem:
            return problem
        parsed = parse_json(text)
        if not parsed.ok:
            return Feedback(f"Invalid JSON. {parsed.error}", error=True)
        if parsed.fixes:
            return Feedback(f"Not valid JSON, but repairable ({', '.join(parsed.fixes)})", error=True)
        return Feedback(f"Valid JSON · {describe(parsed.value)}")
