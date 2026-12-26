"""Every action of the editor belongs to a group and is explained in both languages."""
import json
from pathlib import Path

from app.ui.bridge import scenarios


def test_every_action_has_a_group_and_a_hint():
    actions = {value for _, value in scenarios.ACTION_OPTIONS}
    assert actions == set(scenarios.ACTION_HINTS) == set(scenarios.ACTION_TO_CATEGORY)
    russian = json.loads((Path(scenarios.__file__).parents[2] / "qml/i18n/ru.json").read_text(encoding="utf-8"))
    assert [hint for hint in scenarios.ACTION_HINTS.values() if not russian.get(hint)] == []
