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

    count = Property(int, lambda self: len(self._items), notify=countChanged)
