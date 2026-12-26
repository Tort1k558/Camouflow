"""Colleagues read what happened, not codes, and in their own time."""
from datetime import datetime, timezone
from pathlib import Path

from app.ui.language import load_catalog
from app.ui.team_words import ACTIONS, GROUPS, action_text, activity, moment, people_of

ROOT = Path(__file__).resolve().parents[1]


def test_every_action_has_words_in_russian():
    known = load_catalog("ru", ROOT / "app/qml/i18n").exact
    for text in (*ACTIONS.values(), *GROUPS.values()):
        assert known[text] and known[text[:1].upper() + text[1:]], text
    assert {"role:" + role for role in ("viewer", "operator", "manager", "admin", "owner")} <= set(known)


def test_groups_and_unknown_actions():
    assert action_text("hosted.run") == "worked with a cloud task" and action_text("assignment.create") == "created an assignment"
    assert action_text("assignment.anything") == "changed an assignment" and action_text("new.thing") == "new.thing" and action_text(None) == ""


def test_time_of_this_computer():
    utc = datetime(2026, 12, 26, 13, 59, tzinfo=timezone.utc)
    here = utc.astimezone().strftime("%d.%m.%Y %H:%M")
    assert {moment(value) for value in ("2026-12-26T13:59:35Z", "2026-12-26T13:59:35", "2026-12-26T17:59:35+04:00")} == {here}
    assert moment("") == moment(None) == moment("soon") == ""


def test_who_did_what():
    rows = [{"action": "profile.start", "entity_id": "p1", "user_id": "u1", "created_at": "", "payload": {}}, {"action": "proxy.create", "user_id": "gone", "payload": {"name": {"odd": 1}}}, "damaged"]
    shown = activity(rows, people_of([{"id": "membership", "user_id": "u1", "full_name": "Anna", "email": "a@b.c"}]), {"p1": "Shop"})
    assert [(row["who"], row["action"], row["subject"]) for row in shown] == [("Anna", "started a profile", "Shop"), ("", "added a proxy", "")]
