"""A pattern that is too short is never used, so its translation would be dead."""
import json
from pathlib import Path

import pytest

from app.ui.bridge.shared_ip import ago
from app.ui.language import load_catalog

HERE = Path(__file__).resolve().parents[1] / "app/qml/i18n"


def test_no_translation_is_dead():
    texts = json.loads((HERE / "ru.json").read_text(encoding="utf-8"))
    assert [key for key in texts if "{}" in key and key != "Step {}: {}" and sum(len(part.strip()) for part in key.split("{}")) < 6] == []


@pytest.mark.parametrize("seconds,shown", [(60, "меньше часа назад"), (3700, "час назад"), (5 * 3600, "5 ч назад"), (47 * 3600, "47 ч назад"), (72 * 3600, "3 дн. назад")])
def test_the_age_of_a_visit(seconds, shown):
    assert load_catalog("ru", HERE).message(ago(seconds)) == shown
