"""Changing many team profiles at once."""
import pytest

from app.services import profile_bulk


class Team:
    def __init__(self, count, left=0):
        self.rows, self.left, self.calls = [{"id": f"i{n}", "name": f"P{n}"} for n in range(count)], left, []

    def profiles(self):
        return self.rows

    def change_profiles(self, ids, changes):
        self.calls.append((len(ids), changes))
        return {"changed": len(ids), "left": self.left}

    def delete_profiles(self, ids):
        self.calls.append((len(ids), "delete"))
        return {"deleted": len(ids)}


@pytest.mark.parametrize("action, value, sent, words", [
    ("tag", " shops ", {"group_name": "shops"}, "Tag changed for 2"), ("tag", "", {"group_name": "Default"}, "Tag changed for 2"),
    ("proxy", "free", {"proxies": "free"}, "Every selected"), ("proxy", "", {"proxies": "none"}, "Proxy removed from 2"), ("delete", "", "delete", "2 profiles deleted")])
def test_what_is_sent_to_the_server(action, value, sent, words):
    team = Team(3)
    assert words in profile_bulk.in_team(team, ["P0", "P2"], action, value) and team.calls == [(2, sent)]


def test_missing_proxies_are_told():
    assert "4 profiles are still without" in profile_bulk.in_team(Team(5, left=4), ["P1"], "proxy", "free")


def test_long_lists_go_in_parts():
    team = Team(1100)
    profile_bulk.in_team(team, [row["name"] for row in team.rows], "delete")
    assert [count for count, _ in team.calls] == [500, 500, 100]


@pytest.mark.parametrize("names, action, value", [([], "tag", "x"), (["P0", "Gone"], "delete", ""), (["P0"], "tag", "x" * 81)])
def test_nothing_is_sent_when_something_is_wrong(names, action, value):
    team = Team(2)
    with pytest.raises(ValueError):
        profile_bulk.in_team(team, names, action, value)
    assert team.calls == []
