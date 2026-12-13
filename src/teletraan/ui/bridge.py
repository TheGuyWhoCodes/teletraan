"""The object QML talks to (exposed as `teletraan`)."""

import logging

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from teletraan.search.engine import SearchEngine
from teletraan.search.frecency import Frecency
from teletraan.search.types import Action, Command, Feedback, Result, SearchUpdate, Section
from teletraan.ui.models import ResultModel

log = logging.getLogger(__name__)

TOAST_BEFORE_HIDE_MS = 900  # success messages show this long, then the window hides
RUN_COMMAND = Action("run", "Run Command", "Enter")


class Controller(QObject):
    shown = Signal()        # window was just shown: QML resets the query and focus
    activated = Signal()    # an action ran: the window should hide
    statusChanged = Signal()
    toastChanged = Signal()
    cloudSearchingChanged = Signal()
    _statusPosted = Signal(str)  # thread-safe way for background work to set the status

    def __init__(self, engine: SearchEngine, frecency: Frecency):
        super().__init__()
        self._engine = engine
        self._frecency = frecency
        self._models = {Section.LOCAL: ResultModel(self), Section.CLOUD: ResultModel(self)}
        self._applied_generation = {s: 0 for s in Section}
        self._query = ""
        self._cloud_pending = 0  # cloud providers still searching the current query
        self._status = ""
        self._toast = ""
        self._toast_error = False
        self._hide_timer = QTimer(self, singleShot=True, interval=TOAST_BEFORE_HIDE_MS)
        self._hide_timer.timeout.connect(self.activated)
        engine.updated.connect(self._on_update)
        self._statusPosted.connect(self._set_status)
        self.shown.connect(lambda: self._set_toast(""))

    # ------------------------------------------------------------------ properties

    localResults = Property(QObject, lambda self: self._models[Section.LOCAL], constant=True)
    cloudResults = Property(QObject, lambda self: self._models[Section.CLOUD], constant=True)
    status = Property(str, lambda self: self._status, notify=statusChanged)
    toast = Property(str, lambda self: self._toast, notify=toastChanged)
    toastIsError = Property(bool, lambda self: self._toast_error, notify=toastChanged)
    cloudSearching = Property(bool, lambda self: self._cloud_pending > 0, notify=cloudSearchingChanged)

    def _set_cloud_pending(self, n: int) -> None:
        was = self._cloud_pending > 0
        self._cloud_pending = max(0, n)
        if was != (self._cloud_pending > 0):
            self.cloudSearchingChanged.emit()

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

    # ------------------------------------------------------------------ QML slots

    @Slot(str)
    def search(self, text: str) -> None:
        self._query = text
        self._set_toast("")
        self._set_cloud_pending(self._engine.search(text))

    def _actions(self, result: Result) -> list[Action]:
        if isinstance(result.payload, Command):
            return [RUN_COMMAND]
        return self._engine.providers[result.provider].actions(result)

    @Slot(str, int, str)
    def activate(self, section: str, row: int, which: str) -> None:
        """Run an action. `which` is "primary", "secondary", "copy" or an action id."""
        result = self._models[Section(section)].result(row)
        if result is None:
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

        self._frecency.record(self._query, result.id)  # any action counts as picking it
        log.info("%s %s", action.id, result.id)
        try:
            if isinstance(result.payload, Command):
                feedback = result.payload.run()
            else:
                feedback = self._engine.providers[result.provider].run(result, action.id)
        except Exception:
            log.exception("action %s failed for %s", action.id, result.id)
            feedback = Feedback(f"Couldn't {action.title.lower()}: {result.title} (see log)", error=True)

        if feedback is None:
            self.activated.emit()  # hide right away
        else:
            self._set_toast(feedback.message, feedback.error)
            if not feedback.error:  # errors stay up until you type or press Esc
                self._hide_timer.start()

    @Slot(str, int, result=str)
    def actionHint(self, section: str, row: int) -> str:
        result = self._models[Section(section)].result(row)
        if result is None:
            return ""
        actions = self._actions(result)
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
        # After the cards are in, so "No cloud results" never flashes in between.
        if update.section is Section.CLOUD:
            self._set_cloud_pending(self._cloud_pending - 1)
