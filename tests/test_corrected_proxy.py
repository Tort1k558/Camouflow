"""A proxy corrected on its page is the one that its profile uses."""
import pytest

from app.services import profile_bulk as subject
from app.services.proxy_text import proxy_fields
from app.storage import db

OLD, NEW = "203.0.113.5:1080:u:old", "http://u:new@203.0.113.5:1080"


@pytest.fixture
def rows(monkeypatch):
    rows = {"Anna": {"name": "Anna", "proxy_pool": "G", **proxy_fields(OLD)}, "Boris": {"name": "Boris", "proxy_pool": "G"}}
    monkeypatch.setattr(db, "db_get_accounts", lambda: list(rows.values()))
    monkeypatch.setattr(db, "db_update_account", lambda name, changes: rows[name].update(changes))
    monkeypatch.setattr(db, "db_change_accounts", lambda changes: [rows[name].update(value) for name, value in changes.items()])
    return rows


def test_the_new_password_and_kind_reach_the_profile(rows):
    assert subject.follow_correction("Anna", OLD, NEW, proxy_fields)
    assert (rows["Anna"]["proxy_password"], rows["Anna"]["proxy_scheme"], rows["Anna"]["proxy_pool"]) == ("new", "http", "G")


@pytest.mark.parametrize("owner, old, new", [("Anna", "203.0.113.9:1:x:y", NEW), ("Boris", OLD, NEW), ("Nobody", OLD, NEW)])
def test_a_profile_with_another_proxy_is_left_alone(rows, owner, old, new):
    before = {name: dict(row) for name, row in rows.items()}
    assert not subject.follow_correction(owner, old, new, proxy_fields) and rows == before


def test_the_group_is_renamed_in_its_profiles(rows):
    rows["Boris"]["proxy_pool"] = "Other"
    subject.rename_group("G", "Berlin")
    assert [row["proxy_pool"] for row in rows.values()] == ["Berlin", "Other"]
