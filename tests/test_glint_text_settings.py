"""Profiles of one computer do not draw canvas text in the same way."""
from app.core.glint_launch import DEVICE_FILE, _text_settings, profile_device


def test_neighbours_are_far_from_each_other(tmp_path):
    pairs = []
    for number in range(60):
        root = tmp_path / f"p{number}"
        root.mkdir()
        device = profile_device(root, host_threads=16)
        assert device.valid
        pairs.append((device.text_gamma, device.text_contrast))
    distances = [abs(a[0] - b[0]) + abs(a[1] - b[1]) for i, a in enumerate(pairs) for b in pairs[:i]]
    assert len(set(pairs)) == 60 and min(distances) >= 10


def test_an_existing_profile_keeps_its_own(tmp_path):
    (tmp_path / "a").mkdir()
    first = profile_device(tmp_path / "a", host_threads=16)
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / DEVICE_FILE).write_text("damaged", encoding="utf-8")
    assert profile_device(tmp_path / "a", host_threads=16) == first and profile_device(tmp_path / "b", host_threads=16).valid


def test_the_first_profile_is_not_the_same_on_every_computer(tmp_path):
    assert len({_text_settings(tmp_path / "x") for _ in range(30)}) > 15
