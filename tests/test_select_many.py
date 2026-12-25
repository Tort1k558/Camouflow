"""Selecting many rows is one change, not hundreds of redrawn lists."""
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app.ui.bridge.models import DictListModel  # noqa: E402
from app.ui.bridge.operations import OperationsBridge  # noqa: E402
from app.ui.bridge.proxies import ProxiesBridge  # noqa: E402


def test_one_row_changes_without_resetting_the_list():
    model = DictListModel(["name", "selected"], [{"name": n, "selected": False} for n in "abcd"])
    resets, changes = [], []
    model.modelReset.connect(lambda: resets.append(1))
    model.dataChanged.connect(lambda first, last, roles: changes.append((first.row(), last.row(), len(roles))))
    model.change("selected", True, lambda row: row["name"] in "bc")
    model.change("selected", True, lambda row: row["name"] == "b")  # nothing new
    assert changes == [(1, 2, 1)] and resets == [] and [row["selected"] for row in model.rows()] == [False, True, True, False]


def test_profiles_are_selected_together():
    told = []
    fake = SimpleNamespace(_selection=["a", "x"], changed=SimpleNamespace(emit=lambda: told.append(1)))
    OperationsBridge.selectProfiles(fake, ["a", "b", "b"], True)
    assert fake._selection == ["x", "a", "b"] and told == [1]
    OperationsBridge.selectProfiles(fake, ["a", "b"], False)
    assert fake._selection == ["x"]


def test_all_proxies_means_those_that_are_shown():
    quiet = SimpleNamespace(emit=lambda: None)
    shown = DictListModel(["pool", "index", "selected"], [{"pool": "Home", "index": n, "selected": False} for n in (3, 7)])  # the filter hides the rest
    fake = SimpleNamespace(_model=shown, _selected={("Home", 1)}, modelChanged=quiet, statsChanged=quiet)
    ProxiesBridge.selectShown(fake, True)
    assert fake._selected == {("Home", 1), ("Home", 3), ("Home", 7)} and all(row["selected"] for row in shown.rows())
    ProxiesBridge.selectShown(fake, False)
    assert fake._selected == {("Home", 1)} and not any(row["selected"] for row in shown.rows())
