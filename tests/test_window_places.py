from types import SimpleNamespace

import pytest

from app.services import window_places
from app.services.window_places import places

SCREEN = (0, 0, 1920, 1040)


def test_two_windows_share_a_wide_screen():
    assert places(2, SCREEN) == [(0, 0, 960, 1040), (960, 0, 960, 1040)]


@pytest.mark.parametrize("count", range(1, 13))
@pytest.mark.parametrize("area, scale", [(SCREEN, 1), ((0, 0, 1366, 728), 1), ((100, 40, 2560, 1400), 1.25), ((0, 0, 3840, 2080), 2)])
def test_windows_stay_on_the_screen_and_wide_enough(count, area, scale):
    found = places(count, area, scale)
    assert len(found) == count and len(set(found)) == count
    for x, y, width, height in found:
        assert area[0] <= x and area[1] <= y and x + width <= area[0] + area[2] and y + height <= area[1] + area[3] and width >= 500 * scale


def test_a_grid_covers_the_screen_without_gaps():
    for count in (2, 3, 4, 5, 6):
        assert sum(width * height for _, _, width, height in places(count, SCREEN)) == 1920 * 1040


def test_many_windows_show_their_titles():
    found = places(20, (0, 0, 1366, 728))
    assert all(b[0] > a[0] and b[1] > a[1] for a, b in zip(found, found[1:]))


def test_the_window_belongs_to_the_profile_of_its_folder(monkeypatch, tmp_path):
    one, two = tmp_path / "Shop", tmp_path / "Shop 2"
    rows = [{"ProcessId": 1, "CommandLine": f'chrome.exe "--user-data-dir={one}" about:blank'}, {"ProcessId": 2, "CommandLine": f'"c.exe" --user-data-dir="{two}" --x'},
            {"ProcessId": 3, "CommandLine": f'chrome.exe --type=renderer --user-data-dir="{one}" '}]
    monkeypatch.setattr(window_places.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=window_places.json.dumps(rows)))
    assert window_places._owners({"A": one, "B": two}) == {1: "A", 2: "B"}


def test_a_profile_with_a_large_scale_gets_wider_places():
    found = places(5, SCREEN, 1, narrowest=758)
    assert min(width for _, _, width, _ in found) >= 758 and max(x + width for x, _, width, _ in found) <= 1920


def test_no_window_is_a_low_strip():
    for count in range(2, 9):
        for narrowest in (0, 758, 1012):
            assert min(height for *_, height in places(count, SCREEN, 1, narrowest)) >= min(1040, max(500, narrowest) * 440 // 500)
