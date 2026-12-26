"""The settings of a new profile open once, when the list knows it, and only for the button that makes one."""
from types import SimpleNamespace

from app.ui.bridge.profiles import ProfilesBridge


def test_once_and_when_it_is_known():
    opened, timer = [], SimpleNamespace(isActive=lambda: True, stop=lambda: None)
    bridge = SimpleNamespace(_just_made="profile2", _selection_model=SimpleNamespace(set_rows=lambda rows: None), _lock_refresh_timer=timer, _render_accounts=lambda: None,
                             profileMade=SimpleNamespace(emit=opened.append))
    here = SimpleNamespace(enabled=False)
    ProfilesBridge._accept_accounts(bridge, (here, [{"name": "profile1"}]))  # read before it was made
    assert opened == []
    for _ in range(2):
        ProfilesBridge._accept_accounts(bridge, (here, [{"name": "profile1"}, {"name": "profile2"}]))
    assert opened == ["profile2"] and bridge._just_made == ""
