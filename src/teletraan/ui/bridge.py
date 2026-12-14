"""The object QML talks to (exposed as `teletraan`)."""

import logging
import re
import threading

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from teletraan.search.engine import SearchEngine, describe
from teletraan.search.frecency import Frecency
from teletraan.search.params import resolve
from teletraan.search.types import Action, Command, Feedback, Invocation, Result, SearchUpdate, Section
from teletraan.ui.models import FormModel, ResultModel

log = logging.getLogger(__name__)

TOAST_BEFORE_HIDE_MS = 900  # success messages show this long, then the window hides
RUN_COMMAND = Action("run", "Run Command", "Enter")
EDIT_DETAILS = Action("details", "Edit Details", "Tab")
SCOPE_TRIGGER = re.compile(r"(\S+)\s")  # a keyword followed by a space, at the start


class Controller(QObject):
    shown = Signal()        # window was just shown: QML resets the query and focus
    activated = Signal()    # an action ran: the window should hide
    statusChanged = Signal()
    toastChanged = Signal()
    searchingChanged = Signal()
    scopeChanged = Signal()
    formChanged = Signal()
    queryReplaced = Signal(str)   # QML should set the search text to this (a scope ate the keyword)
    focusForm = Signal()          # QML should move focus into the side panel
    _statusPosted = Signal(str)   # thread-safe way for background work to set the status
    _commandDone = Signal(object)  # Feedback from a background command

    def __init__(self, engine: SearchEngine, frecency: Frecency,
                 keywords: dict[str, list[str]] | None = None):
        super().__init__()
        self._engine = engine
        self._frecency = frecency
        self._models = {Section.LOCAL: ResultModel(self), Section.CLOUD: ResultModel(self)}
        self._applied_generation = {s: 0 for s in Section}
        self._query = ""
        self._slow_pending = 0
        self._status = ""
        self._toast = ""
        self._toast_error = False
        self._busy = False
        self._hide_timer = QTimer(self, singleShot=True, interval=TOAST_BEFORE_HIDE_MS)
        self._hide_timer.timeout.connect(self.activated)

        # Scopes: keyword -> provider name.
        overrides = keywords or {}
        self._keywords = {k.lower(): name for name, p in engine.providers.items()
                          for k in overrides.get(name, p.keywords)}
        self._scope: str | None = None

        # Side panel.
        self._form = FormModel(self)
        self._form_inv: Invocation | None = None   # what the panel shows, overrides applied
        self._form_key = ""                        # "provider.command" the overrides belong to
        self._overrides: dict[str, str] = {}       # field text typed in the panel
        self._inline_raw: dict[str, str] = {}      # field text parsed from the search box

        engine.updated.connect(self._on_update)
        self._statusPosted.connect(self._set_status)
        self._commandDone.connect(self._finish)
        self.shown.connect(self._on_shown)

    # ------------------------------------------------------------------ properties

    localResults = Property(QObject, lambda self: self._models[Section.LOCAL], constant=True)
    cloudResults = Property(QObject, lambda self: self._models[Section.CLOUD], constant=True)
    status = Property(str, lambda self: self._status, notify=statusChanged)
    toast = Property(str, lambda self: self._toast, notify=toastChanged)
    toastIsError = Property(bool, lambda self: self._toast_error, notify=toastChanged)
    searching = Property(bool, lambda self: self._slow_pending > 0, notify=searchingChanged)
    scopeTitle = Property(str, lambda self: self._scope_provider().title if self._scope else "",
                          notify=scopeChanged)
    scopePlaceholder = Property(str, lambda self: (self._scope_provider().placeholder
                                                   or f"Search {self._scope_provider().title}…")
                                if self._scope else "", notify=scopeChanged)
    form = Property(QObject, lambda self: self._form, constant=True)
    formVisible = Property(bool, lambda self: self._form_inv is not None, notify=formChanged)
    formTitle = Property(str, lambda self: self._form_inv.command.title if self._form_inv else "",
                         notify=formChanged)

    def _scope_provider(self):
        return self._engine.providers[self._scope]

    def _set_slow_pending(self, n: int) -> None:
        was = self._slow_pending > 0
        self._slow_pending = max(0, n)
        if was != (self._slow_pending > 0):
            self.searchingChanged.emit()

    def _set_toast(self, message: str, error: bool = False) -> None:
        self._hide_timer.stop()
        self._toast, self._toast_error = message, error
        self.toastChanged.emit()

    def post_status(self, text: str) -> None:
        """Callable from any thread."""
        self._statusPosted.emit(text)

    def _set_status(self, text: str) -> None:
        self._status = text
        self.statusChanged.emit()

    def _on_shown(self) -> None:
        self._set_toast("")
        self._overrides.clear()
        if self._scope is not None:
            self._set_scope(None)
            self.search("")

    # ------------------------------------------------------------------ search and scopes

    @Slot(str)
    def search(self, text: str) -> None:
        if self._scope is None and (m := SCOPE_TRIGGER.match(text)):
            name = self._keywords.get(m.group(1).lower())
            if name:
                self._set_scope(name)
                self.queryReplaced.emit(text[m.end():])  # QML sets the text, which searches again
                return
        self._query = text
        self._set_toast("")
        self._set_slow_pending(self._engine.search(text, self._scope))

    def _set_scope(self, name: str | None) -> None:
        if name != self._scope:
            self._scope = name
            self._overrides.clear()
            self.scopeChanged.emit()

    @Slot()
    def clearScope(self) -> None:
        self._set_scope(None)
        self.search(self._query)

    @Slot(str, int, result=bool)
    def enterScope(self, section: str, row: int) -> bool:
        """Tab on a result: search only its provider. False if already scoped."""
        result = self._models[Section(section)].result(row)
        if result is None or self._scope is not None:
            return False
        self._set_scope(result.provider)
        self._restart_in_scope()
        return True

    def _restart_in_scope(self) -> None:
        """Just entered a scope: start from an empty query."""
        if self._query:
            self.queryReplaced.emit("")   # QML clears the text, which searches
        else:
            self.search("")

    # ------------------------------------------------------------------ side panel

    @Slot(str, int)
    def selectionChanged(self, section: str, row: int) -> None:
        """QML reports the selected row; show the panel if it's a command taking input."""
        result = self._models[Section(section)].result(row)
        inv = result.payload if result is not None and isinstance(result.payload, Invocation) else None
        if inv is None:
            if self._form_inv is not None:
                self._form_inv = None
                self.formChanged.emit()
            return
        key = f"{inv.provider}.{inv.command.id}"
        if key != self._form_key:
            self._form_key, self._overrides = key, {}
        same_command = self._form_inv is not None and self._form_inv.command is inv.command
        self._inline_raw = inv.resolved.raw
        self._form_inv = self._merge(inv)
        if same_command:
            self._form.update(self._form_inv.resolved)
        else:
            self._form.set_fields(inv.command.params, self._form_inv.resolved)
        self.formChanged.emit()

    def _merge(self, inv: Invocation) -> Invocation:
        """The invocation with whatever was typed into the panel taking precedence."""
        raw = {**inv.resolved.raw, **self._overrides}
        return Invocation(inv.command, inv.provider, resolve(inv.command.params, raw))

    @Slot(str, str)
    def setField(self, name: str, text: str) -> None:
        if self._form_inv is None:
            return
        self._overrides[name] = text
        base = Invocation(self._form_inv.command, self._form_inv.provider,
                          resolve(self._form_inv.command.params, self._inline_raw))
        self._form_inv = self._merge(base)
        self._form.update(self._form_inv.resolved)
        self._sync_rows()

    def _sync_rows(self) -> None:
        """Make the command's row describe what will actually run (panel edits included)."""
        if not self._overrides:
            return
        model = self._models[Section.LOCAL]
        for row, result in enumerate(model.rows()):
            inv = result.payload
            if isinstance(inv, Invocation) and f"{inv.provider}.{inv.command.id}" == self._form_key:
                result.title, result.subtitle = describe(self._merge(inv))
                model.changed(row)

    @Slot()
    def submitForm(self) -> None:
        if self._form_inv is not None:
            self._run_invocation(self._form_inv, record_id=f"cmd:{self._form_key}")

    # ------------------------------------------------------------------ actions

    def _actions(self, result: Result) -> list[Action]:
        if isinstance(result.payload, Invocation):
            return [Action("run", result.payload.command.title, "Enter"), EDIT_DETAILS]
        if isinstance(result.payload, Command):
            if result.payload.needs_input:
                return [Action("run", "Open", "Enter")]
            return [RUN_COMMAND]
        return self._engine.providers[result.provider].actions(result)

    @Slot(str, int, str)
    def activate(self, section: str, row: int, which: str) -> None:
        """Run an action. `which` is "primary", "secondary", "copy" or an action id."""
        result = self._models[Section(section)].result(row)
        if result is None or self._busy:
            return
        actions = self._actions(result)
        if which == "primary":
            action = actions[0]
        elif which == "secondary":
            action = actions[1] if len(actions) > 1 else actions[0]
        elif which == "copy":  # Ctrl+Shift+C: whatever "copy" means for this result
            action = next((a for a in actions if a.id.startswith("copy")), None)
        else:
            action = next((a for a in actions if a.id == which), None)
        if action is None:
            return

        if action is EDIT_DETAILS:
            self.focusForm.emit()
            return
        payload = result.payload
        if isinstance(payload, Command) and payload.needs_input:
            # From the main search: open its scope, where it can be filled in.
            self._set_scope(result.provider)
            self._restart_in_scope()
            return
        if isinstance(payload, Invocation):
            inv = self._form_inv if self._form_inv and self._form_inv.command is payload.command \
                else payload
            self._run_invocation(inv, record_id=result.id)
            return

        self._frecency.record(self._query, result.id)  # any action counts as picking it
        log.info("%s %s", action.id, result.id)
        try:
            if isinstance(payload, Command):
                feedback = payload.run()
            else:
                feedback = self._engine.providers[result.provider].run(result, action.id)
        except Exception:
            log.exception("action %s failed for %s", action.id, result.id)
            feedback = Feedback(f"Couldn't {action.title.lower()}: {result.title} (see log)", error=True)
        self._finish(feedback)

    def _run_invocation(self, inv: Invocation, record_id: str) -> None:
        if self._busy:
            return
        cmd, resolved = inv.command, inv.resolved
        if resolved.errors:
            self._set_toast(next(iter(resolved.errors.values())), error=True)
            return
        if missing := resolved.missing(cmd.params):
            self._set_toast(f"{missing[0].title} is required", error=True)
            self.focusForm.emit()
            return
        self._frecency.record(self._query, record_id)
        log.info("run %s.%s", inv.provider, cmd.id)
        values = dict(resolved.values)

        def call() -> Feedback | None:
            try:
                return cmd.run(values)
            except Exception:
                log.exception("command %s failed", cmd.id)
                return Feedback(f"Couldn't {cmd.title.lower()} (see log)", error=True)

        if not cmd.background:
            self._finish(call())
            return
        self._busy = True
        self._set_toast(f"{cmd.title}…")
        threading.Thread(target=lambda: self._commandDone.emit(call()),
                         name=f"command-{cmd.id}", daemon=True).start()

    def _finish(self, feedback: Feedback | None) -> None:
        self._busy = False
        if feedback is not None and not feedback.error:
            self._overrides.clear()   # done with this task; the next one starts fresh
        if feedback is None:
            self.activated.emit()  # hide right away
            return
        self._set_toast(feedback.message, feedback.error)
        if not feedback.error:  # errors stay up until you type or press Esc
            self._hide_timer.start()

    @Slot(str, int, result=str)
    def actionHint(self, section: str, row: int) -> str:
        result = self._models[Section(section)].result(row)
        if result is None:
            return ""
        actions = self._actions(result)
        if self._scope is None and self._keywords and not isinstance(result.payload, (Command, Invocation)):
            actions = [*actions, Action("scope", f"Search {self._engine.providers[result.provider].title}", "Tab")]
        return "     ".join(f"{a.shortcut}  {a.title}" for a in actions if a.shortcut)

    # ------------------------------------------------------------------ engine

    def _on_update(self, update: SearchUpdate) -> None:
        if update.generation != self._engine.generation:
            return  # answer to an older query
        model = self._models[update.section]
        if update.generation > self._applied_generation[update.section]:
            self._applied_generation[update.section] = update.generation
            model.set_results(update.results)
        else:
            model.append_results(update.results)
        if update.section is Section.LOCAL:
            self._sync_rows()
        # After the results are in, so "No results" never flashes in between.
        if update.slow:
            self._set_slow_pending(self._slow_pending - 1)
