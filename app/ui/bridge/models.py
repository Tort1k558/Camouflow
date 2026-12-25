"""Qt models shared by the QML UI bridges."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence

from PyQt6.QtCore import QAbstractListModel, QByteArray, QModelIndex, Qt, pyqtProperty, pyqtSignal, pyqtSlot


def _same(one: Dict[str, Any], other: Dict[str, Any]) -> bool:
    """Do two rows show the same thing, maybe in another state?"""
    keys = ("name", "pool", "address") if "name" in one else ("id",) if "id" in one else tuple(one)
    return all(one.get(key) == other.get(key) for key in keys)


class DictListModel(QAbstractListModel):
    """A small role-based list model backed by dictionaries."""

    countChanged = pyqtSignal()

    def __init__(self, roles: Sequence[str], rows: Iterable[Dict[str, Any]] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._roles = list(dict.fromkeys(str(role) for role in roles))
        self._role_ids = {Qt.ItemDataRole.UserRole + index + 1: role for index, role in enumerate(self._roles)}
        self._rows: List[Dict[str, Any]] = list(rows or [])

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self._rows)

    @pyqtProperty(int, notify=countChanged)
    def count(self) -> int:
        """QML pages ask a model for `count`; without it "no invitations" and "unknown" look the same."""
        return len(self._rows)

    def data(self, index: QModelIndex, role: int = int(Qt.ItemDataRole.DisplayRole)) -> Any:
        if not index.isValid() or index.row() < 0 or index.row() >= len(self._rows):
            return None
        if role == int(Qt.ItemDataRole.DisplayRole):
            return str(self._rows[index.row()].get(self._roles[0], "")) if self._roles else ""
        name = self._role_ids.get(role)
        if not name:
            return None
        return self._rows[index.row()].get(name)

    def roleNames(self) -> Dict[int, QByteArray]:  # noqa: N802
        return {role: QByteArray(name.encode("utf-8")) for role, name in self._role_ids.items()}

    def set_rows(self, rows: Iterable[Dict[str, Any]]) -> None:
        """Show these rows. Only what differs is changed: a complete reset throws a scrolled list back to its beginning,
        and the lists are refreshed all the time while browsers are open."""
        new, old = [dict(row) for row in rows], self._rows
        limit, first = min(len(old), len(new)), 0
        while first < limit and _same(old[first], new[first]):
            first += 1
        last = 0
        while last < limit - first and _same(old[-1 - last], new[-1 - last]):
            last += 1
        if not first and not last:
            if old or new:
                self.beginResetModel()
                self._rows = new
                self.endResetModel()
                self.countChanged.emit()
            return
        nowhere = QModelIndex()
        if len(old) > first + last:
            self.beginRemoveRows(nowhere, first, len(old) - last - 1)
            self._rows = old[:first] + old[len(old) - last:]
            self.endRemoveRows()
        if len(new) > first + last:
            self.beginInsertRows(nowhere, first, len(new) - last - 1)
            self._rows = self._rows[:first] + new[first:len(new) - last] + self._rows[first:]
            self.endInsertRows()
        before, self._rows = self._rows, new
        start = None
        for number in range(len(new) + 1):
            differs = number < len(new) and before[number] != new[number]
            if differs and start is None:
                start = number
            elif not differs and start is not None:
                self.dataChanged.emit(self.index(start), self.index(number - 1))
                start = None
        if len(old) != len(new):
            self.countChanged.emit()

    def change(self, field: str, value: Any, wanted) -> None:
        """Change one field in the rows for which `wanted(row)` is true; the list keeps its place."""
        changed = [number for number, row in enumerate(self._rows) if row.get(field) != value and wanted(row)]
        for number in changed:
            self._rows[number][field] = value
        if changed:
            roles = [role for role, name in self._role_ids.items() if name == field]
            self.dataChanged.emit(self.index(changed[0]), self.index(changed[-1]), roles)

    def rows(self) -> List[Dict[str, Any]]:
        return [dict(row) for row in self._rows]

    @pyqtSlot(int, result="QVariant")
    def get(self, row: int) -> Any:
        if 0 <= int(row) < len(self._rows):
            return dict(self._rows[int(row)])
        return {}
