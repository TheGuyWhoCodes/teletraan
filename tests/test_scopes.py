"""Scopes ("t buy milk"), command rows with parameters, and the side panel's state."""

import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication

from teletraan.search.engine import SearchEngine, scoped_commands
from teletraan.search.frecency import Frecency
from teletraan.search.params import DATE, Param
from teletraan.search.provider import Provider
from teletraan.search.types import Command, Feedback, Invocation, Result, Section
from teletraan.ui.bridge import Controller


class Todo(Provider):
    name = "todo"
    title = "Todo"
    section = Section.CLOUD
    keywords = ("t",)

    def __init__(self):
        self.added = []

    def commands(self):
        return [
            Command("add", "Add Todo", self._add, keywords=("task",),
                    params=(Param("title", "Title", required=True),
                            Param("due", "Due", DATE, aliases=("d",))),
                    input="title"),
            Command("clear", "Clear Done", lambda: Feedback("cleared")),
        ]

    def _add(self, values):
        self.added.append(values)
        return Feedback("added")


class Other(Provider):
    name = "other"
    title = "Other"

    def search(self, query, cancelled):
        return [Result(id="o", title="other " + query, subtitle="", icon="", kind="X",
                       provider=self.name, score=60)]


def app():
    return QCoreApplication.instance() or QCoreApplication([])


def pump(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app().processEvents()
        time.sleep(0.01)


def make(tmp_path: Path):
    app()
    todo, other = Todo(), Other()
    fr = Frecency(tmp_path / "f.db")
    engine = SearchEngine([todo, other], fr)
    ctl = Controller(engine, fr)
    replaced = []
    ctl.queryReplaced.connect(replaced.append)
    return ctl, engine, todo, replaced


def type_(ctl, replaced, text):
    """What the QML search box does: search, and apply text replacements."""
    ctl.search(text)
    while replaced:
        ctl.search(replaced.pop(0))
    pump()


def rows(ctl):
    m = ctl.localResults
    return [m.result(i) for i in range(m.count)]


def test_scoped_commands_parse_input():
    [add, clear] = scoped_commands("", Todo())
    assert isinstance(add.payload, Invocation) and add.title == "Add Todo"
    assert clear.title == "Clear Done"               # no input: listed when the query is empty
    [add] = scoped_commands("buy milk d:tom", Todo())
    assert add.title == "Add Todo “buy milk”"
    assert add.subtitle.startswith("Due ")
    [add] = scoped_commands("x d:nonsense", Todo())
    assert "Can't read" in add.subtitle


def test_keyword_and_space_enters_scope(tmp_path):
    ctl, engine, todo, replaced = make(tmp_path)
    try:
        type_(ctl, replaced, "t ")
        assert ctl.scopeTitle == "Todo"
        type_(ctl, replaced, "buy milk")
        assert [r.title for r in rows(ctl)] == ["Add Todo “buy milk”"]   # only this provider
        assert ctl.formVisible is False                                   # until QML selects it
        ctl.selectionChanged("local", 0)
        assert ctl.formVisible and ctl.formTitle == "Add Todo"
        ctl.clearScope()
        pump()
        assert ctl.scopeTitle == "" and any(r.title == "other buy milk" for r in rows(ctl))
    finally:
        engine.shutdown()


def test_non_keywords_do_not_scope(tmp_path):
    ctl, engine, _, replaced = make(tmp_path)
    try:
        type_(ctl, replaced, "tea time")
        assert ctl.scopeTitle == ""
    finally:
        engine.shutdown()


def test_panel_edits_win_and_run(tmp_path):
    ctl, engine, todo, replaced = make(tmp_path)
    try:
        type_(ctl, replaced, "t ")
        type_(ctl, replaced, "buy milk d:tom")
        ctl.selectionChanged("local", 0)
        ctl.setField("due", "dec 25")
        type_(ctl, replaced, "buy oat milk d:tom")     # inline date changes; panel's stays
        ctl.selectionChanged("local", 0)
        assert "Dec 25" in rows(ctl)[0].subtitle
        ctl.activate("local", 0, "primary")
        assert todo.added and todo.added[0]["title"] == "buy oat milk"
        assert (todo.added[0]["due"].month, todo.added[0]["due"].day) == (12, 25)
        assert ctl.toast == "added"
    finally:
        engine.shutdown()


def test_missing_required_value_is_refused(tmp_path):
    ctl, engine, todo, replaced = make(tmp_path)
    focus = []
    ctl.focusForm.connect(lambda: focus.append(True))
    try:
        type_(ctl, replaced, "t ")
        ctl.selectionChanged("local", 0)
        ctl.activate("local", 0, "primary")
        assert todo.added == []
        assert ctl.toast == "Title is required" and ctl.toastIsError
        assert focus == [True]   # the panel takes focus so you can fill it in
    finally:
        engine.shutdown()


def test_command_with_input_from_main_search_opens_scope(tmp_path):
    ctl, engine, _, replaced = make(tmp_path)
    try:
        type_(ctl, replaced, "add todo")
        [row] = [r for r in rows(ctl) if r.title == "Add Todo"]
        ctl.activate("local", rows(ctl).index(row), "primary")
        while replaced:
            ctl.search(replaced.pop(0))
        pump()
        assert ctl.scopeTitle == "Todo"
    finally:
        engine.shutdown()


def test_keywords_overridable(tmp_path):
    app()
    fr = Frecency(tmp_path / "f.db")
    engine = SearchEngine([Todo()], fr)
    ctl = Controller(engine, fr, {"todo": ["td"]})
    replaced = []
    ctl.queryReplaced.connect(replaced.append)
    try:
        type_(ctl, replaced, "t x")
        assert ctl.scopeTitle == ""
        type_(ctl, replaced, "td x")
        assert ctl.scopeTitle == "Todo"
    finally:
        engine.shutdown()


def test_command_only_providers_are_not_searched(tmp_path):
    ctl, engine, _, replaced = make(tmp_path)
    try:
        assert Todo().searches is False and Other().searches is True
        assert engine.search("hello") == 0      # Todo is cloud but has nothing to search
        assert engine.search("x", scope="todo") == 0
    finally:
        engine.shutdown()
