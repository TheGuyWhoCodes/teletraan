from PySide6.QtCore import QAbstractListModel, QModelIndex, Property, Qt, Signal

from teletraan.search.types import Result
from teletraan.ui.icons import icon_url

_ROLES = {
    Qt.ItemDataRole.UserRole + 1: (b"title", lambda r: r.title),
    Qt.ItemDataRole.UserRole + 2: (b"subtitle", lambda r: r.subtitle),
    Qt.ItemDataRole.UserRole + 3: (b"iconSource", lambda r: icon_url(r.icon)),
    Qt.ItemDataRole.UserRole + 4: (b"kind", lambda r: r.kind),
    Qt.ItemDataRole.UserRole + 5: (b"provider", lambda r: r.provider),
}


class ResultModel(QAbstractListModel):
    """A list of Results for a QML ListView / GridView."""

    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[Result] = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._items)

    def roleNames(self):
        return {role: name for role, (name, _) in _ROLES.items()}

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._items):
            return None
        entry = _ROLES.get(role)
        return entry[1](self._items[index.row()]) if entry else None

    def result(self, row: int) -> Result | None:
        return self._items[row] if 0 <= row < len(self._items) else None

    def set_results(self, results: list[Result]) -> None:
        self.beginResetModel()
        self._items = list(results)
        self.endResetModel()
        self.countChanged.emit()

    def append_results(self, results: list[Result]) -> None:
        if not results:
            return
        start = len(self._items)
        self.beginInsertRows(QModelIndex(), start, start + len(results) - 1)
        self._items.extend(results)
        self.endInsertRows()
        self.countChanged.emit()

    def changed(self, row: int) -> None:
        """A result's fields were edited in place (title/subtitle); refresh its row."""
        if 0 <= row < len(self._items):
            self.dataChanged.emit(self.index(row), self.index(row))

    def rows(self) -> list[Result]:
        return self._items

    count = Property(int, lambda self: len(self._items), notify=countChanged)


class FormModel(QAbstractListModel):
    """The side panel's fields for one command invocation.

    The rows are reset only when a different command is shown; value changes
    (typing in the search box or in a field) update rows in place, so the
    field being edited keeps focus and cursor.
    """

    _FIELDS = [b"name", b"title", b"kind", b"text", b"display", b"error", b"placeholder",
               b"options", b"isRequired"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._params = ()
        self._resolved = None

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._params)

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + i: n for i, n in enumerate(self._FIELDS)}

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._params):
            return None
        i = role - Qt.ItemDataRole.UserRole
        if not 0 <= i < len(self._FIELDS):
            return None
        p, r = self._params[index.row()], self._resolved
        field = self._FIELDS[i].decode()
        if field == "text":   # what the field shows: typed text, or the option it matched
            if p.kind == "choice":
                return r.display.get(p.name) or r.raw.get(p.name, "")
            return r.raw.get(p.name, "")
        if field == "display":
            return r.display.get(p.name, "")
        if field == "error":
            return r.errors.get(p.name, "")
        if field == "options":
            return [label for _, label in p.choices()] if p.choices else []
        if field == "isRequired":
            return p.required
        return getattr(p, field)

    def set_fields(self, params, resolved) -> None:
        self.beginResetModel()
        self._params, self._resolved = tuple(params), resolved
        self.endResetModel()

    def update(self, resolved) -> None:
        self._resolved = resolved
        if self._params:
            self.dataChanged.emit(self.index(0), self.index(len(self._params) - 1))
