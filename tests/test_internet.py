"""A lost connection of this computer is not news about a site."""
import time

import pytest

from app.services import internet, repeats


@pytest.fixture(autouse=True)
def fresh():
    internet._answered.clear()
    internet._silent.clear()
    yield
    internet._answered.clear()
    internet._silent.clear()


def test_a_router_without_its_line(monkeypatch):
    state = {"nobody": True}
    monkeypatch.setattr(internet, "KEPT", 0.1)
    monkeypatch.setattr(internet, "windows_sees_none", lambda: False)
    monkeypatch.setattr(internet, "nobody_answers", lambda: state["nobody"])
    assert not internet.lost()  # these addresses are closed here, that is all we know
    state["nobody"] = False
    assert not internet.lost()
    state["nobody"] = True
    watch = internet.Watch()
    assert internet.lost() and watch.lost()
    time.sleep(0.3)
    assert watch.lost()
    state["nobody"] = False
    time.sleep(0.3)
    watch.lost()
    time.sleep(0.3)
    assert not watch.lost()


@pytest.mark.parametrize("windows, answers, wanted", [(True, False, True), (True, True, False), (False, False, False)])
def test_both_have_to_agree(monkeypatch, windows, answers, wanted):
    monkeypatch.setattr(internet, "windows_sees_none", lambda: windows)
    monkeypatch.setattr(internet, "nobody_answers", lambda: not answers)
    assert internet.lost() is wanted


@pytest.mark.parametrize("inputs, near", [({"page_url": "https://shop.example/x"}, False), ({"page_url": "http://127.0.0.1:80/"}, True), ({"a": "http://192.168.1.5/"}, True),
                                          ({"a": "http://localhost/"}, True), ({"a": "http://nas.local/"}, True), ({"phrase": "In stock"}, False), ({}, False), (None, False), ({"a": "http://[bad"}, False)])
def test_near_sites(inputs, near):
    assert internet.is_near(inputs) is near


def test_an_address_inside_the_steps_counts():
    assert internet.is_near({}, [{"action": "goto", "url": "http://10.0.0.2/"}]) and not internet.is_near({}, [{"action": "goto", "url": "{{page}}"}, {"action": "log", "value": "http://10.0.0.2/"}])


def test_the_window_waits_for_an_answer_and_never_for_the_network(monkeypatch):
    state = {"none": True, "nobody": True}
    monkeypatch.setattr(internet, "KEPT", 0.1)
    monkeypatch.setattr(internet, "windows_sees_none", lambda: state["none"])
    monkeypatch.setattr(internet, "nobody_answers", lambda: time.sleep(0.2) or state["nobody"])
    watch = internet.Watch()
    began = time.monotonic()
    assert watch.lost() and time.monotonic() - began < 0.1  # not known yet
    time.sleep(0.5)
    assert watch.lost()
    state.update(none=False, nobody=False)  # back: it is asked once more
    watch.lost()
    time.sleep(0.5)
    assert not watch.lost()
    internet._answered.clear()
    state.update(none=True, nobody=False)  # Windows is mistaken
    watch.lost()
    time.sleep(0.5)
    assert not watch.lost()


def test_a_task_that_waits_keeps_its_time(tmp_path):
    store = repeats.Repeats(tmp_path / "r.json")
    row = store.add("local", "S", ["A"], {}, 60)
    store.wait(row["id"], "note")
    assert store.rows[0]["next"] == row["next"] and store.rows[0]["note"] == "note"
    store.done(row["id"], row["next"] + 1, True)
    store.again(row["id"], 5.0, "note")
    assert store.rows[0]["next"] == 5.0
