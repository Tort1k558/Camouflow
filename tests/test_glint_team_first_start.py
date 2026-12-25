"""On the second computer of a team Glint starts in a folder that already holds the sign-ins of a colleague."""
import asyncio
import json

import pytest

from app.core import session_snapshot
from app.core.glint_launch import OWN_FILES, claim_folder
from app.core.native.configuration import NativeConfiguration
from app.core.native.runtime import NativeRuntime
from app.services import team_sessions


def problem(folder, tmp_path):
    executable = tmp_path / "chrome.exe"
    executable.write_bytes(b"not a program")
    with pytest.raises(Exception) as caught:
        asyncio.run(NativeRuntime(folder, executable, NativeConfiguration()).start())
    return str(caught.value)


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "native"
    folder.mkdir()
    for name in (session_snapshot.FILE_NAME, team_sessions.STATE_FILE):
        (folder / name).write_text("{}")
    return folder


def test_a_folder_with_our_files_only_is_accepted_by_the_engine(folder, tmp_path):
    assert {session_snapshot.FILE_NAME, team_sessions.STATE_FILE} <= OWN_FILES
    assert "own empty profile" in problem(folder, tmp_path)
    assert claim_folder(folder) and not claim_folder(folder)
    text = problem(folder, tmp_path)
    assert "own empty profile" not in text and "identity" not in text


@pytest.mark.parametrize("name", ["Local State", "Default", "camouflow-other.json"])
def test_a_foreign_profile_is_never_claimed(folder, tmp_path, name):
    (folder / name).write_text("{}")
    assert not claim_folder(folder) and "own empty profile" in problem(folder, tmp_path)


def test_empty_missing_and_known_folders_are_left_alone(tmp_path):
    assert not claim_folder(tmp_path / "missing")
    (tmp_path / "new").mkdir()
    assert not claim_folder(tmp_path / "new") and not list((tmp_path / "new").iterdir())
    (tmp_path / "new" / "camouflow-native.json").write_text(json.dumps({"engine": "other"}))
    assert not claim_folder(tmp_path / "new")
