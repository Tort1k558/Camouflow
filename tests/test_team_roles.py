"""A team is usable for every role; lists the role may not read never disable it."""
from concurrent.futures import Future

import pytest

from app.services.server_client import ServerClientError, ServerSession
from app.ui.bridge.models import DictListModel
from app.ui.bridge.user import UserBridge


class Client:
    configured = True

    def __init__(self, role, refuse=(), superadmin=False):
        self.session = ServerSession(True, "https://camouflow.site", "t", "r", "studio", "ivan@test.local")
        self.role, self.refuse, self.superadmin, self.asked = role, refuse, superadmin, []

    def request_async(self, method, path):
        name = path.rsplit("/", 1)[1].split("?")[0]
        self.asked.append(name)
        future = Future()
        if name in self.refuse:
            future.set_exception(ServerClientError("403: Insufficient permissions"))
        else:
            future.set_result({"user": {"is_superadmin": self.superadmin}, "teams": [{"id": "own", "role": "owner"}, {"id": "studio", "role": self.role}]} if name == "context" else [{"id": name}])
        return future


@pytest.mark.parametrize("role", ["viewer", "operator", "manager"])
def test_history_and_invitations_are_not_asked_for_below_admin(role):
    client = Client(role, refuse=("audit-log", "invites"))
    data = UserBridge._load_team(client)
    assert client.asked == ["context", "members"]
    assert data["members"] and data["audit"] == [] and data["sent_invites"] == []


@pytest.mark.parametrize("role, superadmin", [("admin", False), ("owner", False), ("viewer", True)])
def test_admins_get_everything(role, superadmin):
    data = UserBridge._load_team(Client(role, superadmin=superadmin))
    assert data["members"] and data["audit"] and data["sent_invites"]


def test_a_refused_list_does_not_break_the_team_but_a_lost_account_does():
    data = UserBridge._load_team(Client("admin", refuse=("members", "audit-log")))
    assert data["context"]["teams"] and data["members"] == [] and data["sent_invites"]
    with pytest.raises(ServerClientError):
        UserBridge._load_team(Client("admin", refuse=("context",)))


def test_models_tell_qml_how_many_rows_they_have():
    model, seen = DictListModel(["id"]), []
    model.countChanged.connect(lambda: seen.append(model.count))
    assert model.count == 0 and model.property("count") == 0
    model.set_rows([{"id": 1}, {"id": 2}])
    assert model.property("count") == 2 and seen == [2]
