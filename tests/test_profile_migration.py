"""Moving from another browser: foreign cookie exports and many profiles at once."""
import json
from types import SimpleNamespace

import pytest

from app.services.cookie_formats import read_cookies
from app.services.profile_batch import next_names, plan
from app.storage import db
from app.ui.bridge import profiles
from app.ui.bridge.profiles import ProfilesBridge


def draft(value):
    return ProfilesBridge._cookie_draft(value if isinstance(value, str) else json.dumps(value))


def test_extension_export():
    source = [{"domain": ".shop.example", "expirationDate": 1893456000.5, "hostOnly": False, "httpOnly": True, "name": "sid", "path": "/",
               "sameSite": "no_restriction", "secure": True, "session": False, "storeId": "0", "value": "abc", "id": 1},
              {"domain": "shop.example", "hostOnly": True, "httpOnly": False, "name": "cart", "path": "/", "sameSite": "unspecified", "secure": False,
               "session": True, "value": ""},
              {"domain": "shop.example", "name": "old", "value": "1", "path": "/", "sameSite": "no_restriction", "secure": False},
              {"domain": "shop.example", "name": "null", "value": "1", "path": "/", "sameSite": None, "expirationDate": 1893456000000}]
    first, second, third, fourth = draft(source)
    assert first == {"name": "sid", "domain": ".shop.example", "value": "abc", "path": "/", "httpOnly": True, "secure": True, "sameSite": "None", "expires": 1893456000.5}
    assert second["expires"] == -1 and "sameSite" not in second
    assert "sameSite" not in third
    assert fourth["expires"] == 1893456000 and "sameSite" not in fourth


def test_cookies_txt():
    text = ("# Netscape HTTP Cookie File\r\n\r\n.shop.example\tTRUE\t/\tTRUE\t1893456000\tsid\tabc\r\n"
            "#HttpOnly_shop.example\tFALSE\t/a\tFALSE\t0\tsession\tx=y z\r\nshop.example\tFALSE\t/\tFALSE\t0\tempty\t\r\n")
    assert draft(text) == [
        {"name": "sid", "domain": ".shop.example", "value": "abc", "path": "/", "secure": True, "httpOnly": False, "expires": 1893456000},
        {"name": "session", "domain": "shop.example", "value": "x=y z", "path": "/a", "secure": False, "httpOnly": True, "expires": -1},
        {"name": "empty", "domain": "shop.example", "value": "", "path": "/", "secure": False, "httpOnly": False, "expires": -1}]


def test_storage_state_and_own_format_are_unchanged():
    own = [{"name": "a", "domain": "b.example", "value": "c", "path": "/", "sameSite": "Lax", "secure": False, "httpOnly": True, "expires": -1}]
    assert draft(own) == own == draft({"cookies": own, "origins": []})


@pytest.mark.parametrize("text", ["", "hello", "a\tb", "{", "{}", '"x"', "# only a comment\t", "a\tb\tc\td\tsoon\tf\tg"])
def test_other_text_is_refused(text):
    with pytest.raises(ValueError):
        draft(text)


def test_names_continue_after_existing_ones():
    assert next_names("Shop", 1, []) == ["Shop"]
    assert next_names("Shop", 3, ["shop 01", "Shop 07", "Shopping 20", "Shop x"]) == ["Shop 08", "Shop 09", "Shop 10"]
    assert next_names("Shop", 1, ["Shop"]) == ["Shop 01"]
    assert next_names("A", 120, [])[::119] == ["A 001", "A 120"]


@pytest.mark.parametrize("change,problem", [
    ({"name": " "}, "name"), ({"count": "0"}, "how many"), ({"count": "many"}, "how many"), ({"count": "501"}, "500"),
    ({"source": "list", "proxies": "\n"}, "Paste"), ({"source": "list", "proxies": "10.0.0.1:1080\nnonsense"}, "line 2"),
])
def test_mistakes_are_explained(change, problem):
    with pytest.raises(ValueError, match=problem):
        plan({"name": "Shop", "count": "2", **change}, [], ProfilesBridge._parse_proxy_value)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(profiles, "server_enabled", lambda: False)
    settings = {"proxy_pools": json.dumps({"EU": {"proxies": [{"value": f"socks5://u:p@10.0.0.{i}:1080"} for i in range(1, 4)]}})}
    monkeypatch.setattr(profiles, "db_get_setting", settings.get)
    monkeypatch.setattr(profiles, "db_set_setting", settings.__setitem__)
    notes, done = [], []
    bridge = SimpleNamespace(_ensure_allowed=lambda role: True, _parse_proxy_value=ProfilesBridge._parse_proxy_value, notes=notes, done=done,
                             settings=settings, profilesCreated=SimpleNamespace(emit=lambda error: done.append(error)))

    def take(pool, name):
        pools = json.loads(settings["proxy_pools"])
        entry = next((e for e in pools[pool]["proxies"] if not e.get("assigned_to")), None)
        if entry is None:
            raise ValueError("No available proxy in this pool")
        entry["assigned_to"] = name
        settings["proxy_pools"] = json.dumps(pools)
        return ProfilesBridge._parse_proxy_value(entry["value"])

    bridge._take_proxy_from_pool = take
    bridge._mutate = lambda work: notes.append(work(None))
    return bridge


def create(bridge, **form):
    ProfilesBridge.createProfiles(bridge, json.dumps({"name": "Shop", "count": "3", "engine": "camoufox", "tag": "eu", "source": "none", **form}))
    return db.db_get_accounts()


def test_each_profile_gets_its_own_proxy(workspace):
    rows = create(workspace, source="list", proxies="10.1.0.1:1080:u:p\n\n10.1.0.2:1080:u:p")
    assert [(row["name"], row["proxy_host"], row["stage"]) for row in rows] == [("Shop 01", "10.1.0.1", "eu"), ("Shop 02", "10.1.0.2", "eu")]
    assert workspace.done == [""]


def test_pool_proxies_are_assigned_once(workspace):
    rows = create(workspace, source="pool", pool="EU")
    assert len({row["proxy_host"] for row in rows}) == 3


def test_too_small_pool_changes_nothing(workspace):
    before = workspace.settings["proxy_pools"]
    assert create(workspace, source="pool", pool="EU", count="4") == []
    assert workspace.settings["proxy_pools"] == before and "3 free" in workspace.done[-1] or "No available" in workspace.done[-1]


def test_mistake_is_returned_to_the_form(workspace):
    assert create(workspace, count="x") == [] and "how many" in workspace.done[-1]


SOURCE = {"name": "Shop 03", "stage": "eu", "_browser_engine": "cloakbrowser", "extra_fields": {"password": "SECRET", "secret_key": "SECRET"}, "proxy_host": "10.9.9.9", "proxy_port": 1080,
          "_notes": "SECRET", "cloakbrowser_settings": {"start_pages": ["https://shop.test"], "extension_choice": ["a"], "humanize": False, "variables": {"password": "SECRET"},
                                                        "fingerprint_seed": 42, "user_agent": "SECRET", "gpu_renderer": "SECRET", "extra_http_headers": {"Authorization": "SECRET"}}}


def test_a_copy_has_the_settings_and_nothing_of_the_account(workspace):
    from app.services.profile_batch import base_name
    workspace._cached_account, workspace._settings_dict = (lambda name: SOURCE if name == "Shop 03" else None), ProfilesBridge._settings_dict
    assert ProfilesBridge.copyForm(workspace, "Shop 03") == {"name": "Shop", "tag": "eu", "engine": "cloakbrowser"}
    rows = create(workspace, like="Shop 03", engine="cloakbrowser", count="2")
    assert [row["cloakbrowser_settings"] for row in rows] == [{"start_pages": ["https://shop.test"], "extension_choice": ["a"], "humanize": False}] * 2
    assert "SECRET" not in json.dumps(rows) and not any(row.get("proxy_host") for row in rows)
    assert create(workspace, like="Shop 03", engine="cloakbrowser", count="1")[-1]["name"] == "Shop 03"
    rows = db.db_get_accounts()
    assert create(workspace, like="gone") == rows and "no longer exists" in workspace.done[-1]
    assert [base_name(name) for name in ("Shop 03", "Shop", "2024", "Shop3", " A  7 ")] == ["Shop", "Shop", "2024", "Shop3", "A"]


def test_several_profiles_in_a_team(workspace):
    made, given = [], []
    client = SimpleNamespace(profiles=lambda: [{"name": "Shop 01"}], create_profile=lambda row: made.append(row) or {"id": f"id{len(made)}"},
                             create_proxy=lambda row: {"id": "proxy:" + row["value"]}, update_proxy=lambda proxy, change: given.append((proxy, change["assigned_profile_id"])))
    workspace._mutate = lambda work: workspace.notes.append(work(client))
    workspace._cached_account, workspace._settings_dict = (lambda name: SOURCE), ProfilesBridge._settings_dict
    create(workspace, like="Shop 03", engine="cloakbrowser", source="list", proxies="10.1.0.1:1080:u:p\n10.1.0.2:1080:u:p")
    assert [row["name"] for row in made] == ["Shop 02", "Shop 03"] and all(row["settings"]["start_pages"] for row in made) and "SECRET" not in json.dumps(made)
    assert given == [("proxy:socks5://u:p@10.1.0.1:1080", "id1"), ("proxy:socks5://u:p@10.1.0.2:1080", "id2")] and workspace.done == [""] and db.db_get_accounts() == []


def test_a_team_is_told_how_many_were_made(workspace):
    from app.services.server_client import ServerClientError
    made = []

    def make(row):
        if made:
            raise ServerClientError("Limit")
        made.append(row)
        return {"id": "1"}
    workspace._mutate = lambda work: workspace.notes.append(work(SimpleNamespace(profiles=lambda: [], create_profile=make)))
    create(workspace)
    assert workspace.done == ["Created 1 of 3 profiles. Limit"]
