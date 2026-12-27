"""Glint comes by itself while the person looks around."""
import time

import pytest
from PyQt6.QtWidgets import QApplication

from app.core import engine_download, glint_install
from app.ui.bridge import glint

APP = QApplication.instance() or QApplication([])  # kept: a collected application takes Qt down with it


@pytest.fixture
def desk(monkeypatch):
    monkeypatch.setattr(engine_download, "_listeners", [])
    settings, asked, state = {}, [], {"installed": None, "engine": "native", "paid": False, "work": lambda cancelled: None}
    monkeypatch.setattr(glint_install, "installed", lambda: state["installed"])
    monkeypatch.setattr(glint.db, "db_get_browser_engine", lambda: state["engine"])
    monkeypatch.setattr(glint.db, "db_get_setting", settings.get)
    monkeypatch.setattr(glint.db, "db_set_setting", settings.__setitem__)
    monkeypatch.setattr(glint.db, "db_get_native_defaults", dict)
    monkeypatch.setattr(glint, "_paid_by_the_megabyte", lambda: state["paid"])
    monkeypatch.setattr(glint_install, "CLOSING", type(glint_install.CLOSING)())
    monkeypatch.setenv("CAMOUFLOW_GLINT_PRELOAD", "1")

    def prepare(values, cancelled):
        asked.append(values)
        state["work"](cancelled)

    monkeypatch.setattr(engine_download, "prepare_glint", prepare)
    monkeypatch.setattr(glint_install, "update_available", lambda: state.get("old", False))
    monkeypatch.setattr(engine_download, "update_glint", lambda cancelled: prepare("update", cancelled))
    bridge = glint.GlintBridge()

    def settle():
        end = time.monotonic() + 5
        while bridge._preloading and time.monotonic() < end:
            APP.processEvents()
            time.sleep(.005)
        assert not bridge._preloading
    yield bridge, state, settings, asked, settle


def test_it_comes_once_and_is_known(desk):
    bridge, state, _settings, asked, settle = desk
    state["work"] = lambda cancelled: state.update(installed={"version": "159"})
    bridge.preload()
    settle()
    assert bridge.installed and len(asked) == 1
    bridge.preload()
    assert len(asked) == 1


@pytest.mark.parametrize("change", [{"engine": "camoufox"}, {"paid": True}, {"installed": {"version": "159"}}])
def test_when_it_is_not_wanted(desk, change):
    bridge, state, _settings, asked, _settle = desk
    state.update(change)
    bridge.preload()
    assert not asked and not bridge.canCancel


def test_only_the_installed_program_does_it(desk, monkeypatch):
    monkeypatch.delenv("CAMOUFLOW_GLINT_PRELOAD")
    desk[0].preload()
    assert not desk[3]


def test_cancelled_by_a_person_it_does_not_come_again(desk):
    bridge, state, settings, asked, settle = desk

    def work(cancelled):
        end = time.monotonic() + 5
        while not cancelled() and time.monotonic() < end:
            time.sleep(.005)
        raise glint_install.Cancelled("Installation cancelled")

    state["work"] = work
    bridge.preload()
    assert bridge.canCancel
    bridge.cancel()
    settle()
    assert settings[glint.PRELOAD] == "off"
    bridge.preload()
    assert len(asked) == 1


def test_a_failure_is_not_shouted_and_tried_again_later(desk, monkeypatch):
    bridge, state, settings, _asked, settle = desk
    later = []
    monkeypatch.setattr(glint.QTimer, "singleShot", lambda wait, call: later.append((wait, call)))

    def work(cancelled):
        raise RuntimeError("Glint was not installed: no connection")

    state["work"] = work
    bridge.preload()
    settle()
    assert later == [(glint.AGAIN, bridge.preload)] and bridge.error == "" and glint.PRELOAD not in settings


def test_closing_is_not_a_refusal(desk):
    bridge, _state, settings, asked, _settle = desk
    bridge.shutdown()
    bridge.preload()
    assert not asked and glint.PRELOAD not in settings and glint_install.CLOSING.is_set()


@pytest.mark.parametrize("engine", ["native", "camoufox"])
def test_an_old_glint_is_updated_whatever_new_profiles_use(desk, engine):
    bridge, state, _settings, asked, settle = desk
    state.update(installed={"version": "159"}, old=True, engine=engine, work=lambda cancelled: state.update(old=False))
    bridge.preload()
    settle()
    bridge.preload()
    assert asked == ["update"]
