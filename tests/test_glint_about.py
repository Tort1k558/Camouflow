"""The computer of a Glint profile in words."""
import json

import pytest

from app.core import glint_device, glint_launch
from app.services import glint_about


@pytest.fixture(autouse=True)
def computer(monkeypatch):
    monkeypatch.setattr(glint_device, "host_gpu", lambda: ("1002", "73df"))
    monkeypatch.setattr(glint_about, "_host_card", lambda: "AMD Radeon RX 6700 XT")
    monkeypatch.setattr(glint_launch, "host_screen", lambda: (1920, 1080, 40, 1.0))


def write(root, **values):
    device = {"text_gamma": 180, "text_contrast": 50, "threads": 8, "memory": 16, "gpu": "73ff:AMD Radeon RX 6600", "scale": 125, "chrome": True, "locale": "pl-PL", **values}
    (root / glint_launch.DEVICE_FILE).write_text(json.dumps({"schema": 1, **device}), encoding="utf-8")


def test_the_device_is_told(tmp_path):
    assert glint_about.about(tmp_path, {}) == {}
    write(tmp_path)
    assert glint_about.about(tmp_path, {}) == {"threads": "8", "memory": "16", "card": "AMD Radeon RX 6600", "screen": "1536 × 864, 125%"}
    write(tmp_path, scale=0, gpu="")
    assert glint_about.about(tmp_path, {}) == {"threads": "8", "memory": "16", "card": "AMD Radeon RX 6700 XT", "screen": "1920 × 1080"}


def test_on_another_computer_the_card_is_the_real_one(tmp_path):
    write(tmp_path, gpu="2503:NVIDIA GeForce RTX 3060")
    assert glint_about.about(tmp_path, {})["card"] == "AMD Radeon RX 6700 XT"


def test_a_page_size_of_the_person_and_a_damaged_file(tmp_path):
    write(tmp_path)
    assert glint_about.about(tmp_path, {"window_width": 1200, "window_height": 800})["screen"] == "1200 × 800"
    write(tmp_path, threads=7)
    assert glint_about.about(tmp_path, {}) == {}


def test_another_computer_is_really_another(tmp_path, monkeypatch):
    from app.core import glint_install
    monkeypatch.setattr(glint_install, "supports_whole_device", lambda path: True)
    monkeypatch.setattr(glint_install, "supports_chrome_name", lambda path: True)
    monkeypatch.setattr(glint_launch.os, "cpu_count", lambda: 4)
    root = tmp_path / "profile"
    root.mkdir()
    write(root, threads=4, memory=8, scale=0)
    for _ in range(12):
        before = (root / glint_launch.DEVICE_FILE).read_bytes()
        old = json.loads(before)
        glint_about.choose_another(root, tmp_path / "chrome.exe")
        new = json.loads((root / glint_launch.DEVICE_FILE).read_bytes())
        assert (old["gpu"], old["scale"], old["memory"]) != (new["gpu"], new["scale"], new["memory"]) and new["threads"] == 4 and glint_about.about(root, {})
        assert (root / glint_launch.DEVICE_FILE).with_suffix(".previous").read_bytes() == before


def test_a_failure_keeps_the_old_one(tmp_path, monkeypatch):
    write(tmp_path)
    before = (tmp_path / glint_launch.DEVICE_FILE).read_bytes()
    monkeypatch.setattr(glint_launch, "profile_device", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        glint_about.choose_another(tmp_path, tmp_path / "chrome.exe")
    assert (tmp_path / glint_launch.DEVICE_FILE).read_bytes() == before


def test_the_device_travels_with_the_sign_ins_of_a_team(tmp_path):
    from app.services import shared_session
    ours, theirs = tmp_path / "ours", tmp_path / "theirs"
    ours.mkdir()
    theirs.mkdir()
    write(ours)
    write(theirs, threads=12, memory=8, gpu="", scale=0)
    key, place = shared_session.parse_team_key(shared_session.new_team_key()), shared_session.Place("t", "p", "native", 1)
    sealed = shared_session.seal(key, place, [], 0, glint_about.read(ours))
    assert shared_session.unseal(key, place, sealed, 0) == []
    cookies, device = shared_session.unseal_all(key, place, sealed, 0)
    assert glint_about.take(theirs, device) and glint_about.read(theirs) == glint_about.read(ours)
    assert not glint_about.take(theirs, device)
    assert shared_session.unseal_all(key, place, shared_session.seal(key, place, [], 0), 0) == ([], None)


def test_a_damaged_device_is_not_taken_and_an_own_choice_stays_until_it_is_sent(tmp_path):
    write(tmp_path)
    mine = glint_about.read(tmp_path)
    for bad in ({}, {"threads": 7}, {**mine, "threads": "8"}, {**mine, "gpu": "x" * 200}):
        assert not glint_about.take(tmp_path, bad)
    other = {**mine, "threads": 12}
    (tmp_path / glint_launch.DEVICE_FILE).with_suffix(glint_about.CHOSEN).touch()
    assert not glint_about.take(tmp_path, other) and glint_about.read(tmp_path) == mine
    glint_about.sent(tmp_path)
    assert glint_about.take(tmp_path, other) and glint_about.read(tmp_path) == other


def test_a_computer_with_nothing_to_choose_from_says_so(tmp_path, monkeypatch):
    from app.core import glint_install
    monkeypatch.setattr(glint_install, "supports_whole_device", lambda path: False)
    monkeypatch.setattr(glint_install, "supports_chrome_name", lambda path: True)
    monkeypatch.setattr(glint_launch, "profile_device", lambda root, *a: write(root, threads=4, memory=8, gpu="", scale=0) or glint_launch.GlintDevice(**glint_about.read(root)))
    write(tmp_path, threads=4, memory=8, gpu="", scale=0)
    assert glint_about.choose_another(tmp_path, tmp_path / "chrome.exe") is False
    write(tmp_path, threads=8, memory=8, gpu="", scale=0)
    assert glint_about.choose_another(tmp_path, tmp_path / "chrome.exe") is True
