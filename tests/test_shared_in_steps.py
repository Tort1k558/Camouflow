"""A variable "for all profiles" works in the steps of every profile; the profile's own one wins."""
from types import SimpleNamespace

from app.services.steps import helpers


def runner(own, shared):
    kind = next(item for item in vars(helpers).values() if isinstance(item, type) and hasattr(item, "_apply_template"))
    one = object.__new__(type("R", (kind,), {}))
    one.variables, one.shared_manager = own, SimpleNamespace(get=lambda name, default=None: shared.get(name, default))
    return one


def test_shared_values_are_put_into_texts():
    one = runner({"name": "A", "empty": ""}, {"city": "Warsaw", "name": "no", "empty": "no", "rows": ["a", "b"]})
    assert one._apply_template("https://a.example/{{city}}/{{name}}/{{empty}}/{{ city }}") == "https://a.example/Warsaw/A//Warsaw"
    assert one._apply_template("{{rows}}") == "a\nb" and one._apply_template("x{{nothing}}y") == "xy"
    assert one._lacking("{{city}}{{empty}}{{name}}") == "" and "no variable nothing" in one._lacking("{{nothing}}")


def test_the_list_of_the_settings_is_read_before_a_run(monkeypatch):
    import json

    from app.core.shared_vars import SharedVarsManager
    from app.storage import db

    saved = {"city": {"type": "string", "value": "Warsaw"}, "codes": {"type": "list", "value": ["a", "b"]}, "old": "plain"}
    monkeypatch.setattr(db, "db_get_setting", lambda key: json.dumps(saved) if key == "shared_variables" else None)
    manager = SharedVarsManager()
    manager.reload()
    assert (manager.get("city"), manager.get("codes"), manager.get("old")) == ("Warsaw", ["a", "b"], "plain")
    assert manager.pop_first("codes")[0] == "a"
    manager.set("city", "Lodz")  # a scenario has changed it, the settings have not
    manager.set("made", "1")
    manager.reload()
    assert (manager.get("city"), manager.get("codes"), manager.get("made")) == ("Lodz", "b", "1")
    saved["city"] = {"type": "string", "value": "Krakow"}  # the person has
    del saved["old"]
    manager.reload()
    assert manager.get("city") == "Krakow" and manager.get("old") is None and manager.get("made") == "1"
