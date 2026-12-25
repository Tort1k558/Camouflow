"""Lists change in place, and what QML sees is always the same as after a complete reset."""
import random

from PyQt6.QtCore import QAbstractListModel, QModelIndex

from app.ui.bridge.models import DictListModel


class Mirror:
    """Follows the signals of the model as a view does."""

    def __init__(self, model):
        self.model, self.resets = model, 0
        self.rows = self.read()
        model.modelReset.connect(self.reset)
        model.rowsRemoved.connect(lambda _, first, last: self.rows.__delitem__(slice(first, last + 1)))
        model.rowsInserted.connect(lambda _, first, last: self.rows.__setitem__(slice(first, first), [self.row(n) for n in range(first, last + 1)]))
        model.dataChanged.connect(lambda a, b, *_: self.rows.__setitem__(slice(a.row(), b.row() + 1), [self.row(n) for n in range(a.row(), b.row() + 1)]))

    def row(self, number):
        return {name: self.model.data(self.model.index(number), role) for role, name in self.model._role_ids.items()}

    def read(self):
        return [self.row(number) for number in range(self.model.rowCount(QModelIndex()))]

    def reset(self):
        self.resets += 1
        self.rows = self.read()


def rows(*names, **changed):
    return [{"name": name, "status": changed.get(name, "")} for name in names]


def test_a_new_state_does_not_reset_the_list():
    model = DictListModel(["name", "status"], rows(*"abcdef"))
    view, counts = Mirror(model), []
    model.countChanged.connect(lambda: counts.append(1))
    model.set_rows(rows(*"abcdef", b="open", e="open"))
    model.set_rows(rows(*"abcxdef", b="open"))
    model.set_rows(rows(*"abcef"))
    assert view.resets == 0 and view.rows == rows(*"abcef") and counts == [1, 1]


def test_another_list_starts_from_the_beginning():
    model = DictListModel(["name", "status"], rows(*"abc"))
    view = Mirror(model)
    model.set_rows(rows(*"xyz"))
    model.set_rows([])
    model.set_rows([])
    model.set_rows(rows("a"))
    assert view.resets == 3 and view.rows == rows("a")


def test_every_change_ends_in_the_right_list():
    assert issubclass(DictListModel, QAbstractListModel)
    chance = random.Random(7)
    for keys in (("name",), ("id",), ("pool", "name", "address")):
        model = DictListModel([*keys, "status"])
        view = Mirror(model)
        for _ in range(400):
            wanted = [{**{key: f"{key}{number}" for key in keys}, "status": chance.randrange(3)} for number in chance.sample(range(12), chance.randrange(12))]
            if chance.random() < 0.7:
                wanted.sort(key=lambda row: row[keys[0]])
            model.set_rows(wanted)
            assert view.rows == wanted == model.rows()
