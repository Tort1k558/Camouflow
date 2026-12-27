"""Opening together with Windows, in a registry folder of its own."""
import sys
import uuid
from pathlib import Path
from unittest.mock import Mock

import pytest

from app import autostart
from app.ui import qml_app

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows registry")
PROGRAM = Path(r"C:\Users\Иван Петров\CamouFlow\CamouFlow.exe")


@pytest.fixture
def registry(monkeypatch):
    import winreg

    root = rf"Software\CamouFlow-tests-{uuid.uuid4().hex}"
    monkeypatch.setattr(autostart, "RUN", root + r"\Run")
    monkeypatch.setattr(autostart, "APPROVED", root + r"\Approved")
    yield winreg
    for place in (autostart.RUN, autostart.APPROVED, root):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, place)
        except FileNotFoundError:
            pass


def test_it_is_off_until_turned_on_and_belongs_to_one_copy(registry):
    assert not autostart.enabled(PROGRAM)
    autostart.set_enabled(PROGRAM, True)
    assert autostart.enabled(PROGRAM) and not autostart.enabled(Path(r"D:\Other\CamouFlow.exe"))
    assert autostart._read(autostart.RUN) == f'"{PROGRAM}" --background'
    autostart.set_enabled(PROGRAM, False)
    autostart.set_enabled(PROGRAM, False)
    assert not autostart.enabled(PROGRAM)


def test_the_choice_in_task_manager_is_respected(registry):
    autostart.set_enabled(PROGRAM, True)
    with registry.CreateKey(registry.HKEY_CURRENT_USER, autostart.APPROVED) as key:
        registry.SetValueEx(key, autostart.NAME, 0, registry.REG_BINARY, bytes([3] + [0] * 11))
    assert not autostart.enabled(PROGRAM)
    autostart.set_enabled(PROGRAM, True)
    assert autostart.enabled(PROGRAM)


@pytest.mark.parametrize("arguments, shown, code, warned", [(["x"], True, 0, False), (["x"], False, 1, True), (["x", "--background"], False, 0, False)])
def test_a_second_start_shows_the_window_and_is_silent_in_background(monkeypatch, arguments, shown, code, warned):
    from PyQt6.QtWidgets import QMessageBox

    from app.services.workspace_lock import WorkspaceInUseError
    warning = Mock()
    monkeypatch.setattr(QMessageBox, "warning", warning)
    monkeypatch.setattr(qml_app, "QmlApplication", Mock(side_effect=WorkspaceInUseError("open")))
    monkeypatch.setattr(qml_app, "show_open_window", lambda: shown)
    assert qml_app.run_qml_app(arguments) == code and warning.called is warned
