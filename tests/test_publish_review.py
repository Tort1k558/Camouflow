"""A published scenario is read by everybody: passwords do not get there."""
import importlib.util
from pathlib import Path

import pytest

from app.services.publish_review import review

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("step, part, stops", [
    ({"action": "type", "selector": "#password", "value": "Qwe123"}, "password", True),
    ({"action": "type", "selector": "input", "label": "Пароль", "value": "Qwe123"}, "password", True),
    ({"action": "http_request", "headers": "Authorization: token=abcdef123456"}, "password", True),
    ({"action": "goto", "value": "https://ivan:secret@shop.example/"}, "password", True),
    ({"action": "type", "selector": "#n", "value": "4111 1111 1111 1111"}, "bank card", True),
    ({"action": "goto", "value": "https://shop.example/in?session_id=8f7a6b5c4d3e"}, "key in it", False),
    ({"action": "type", "selector": "#m", "value": "ivan@shop.example"}, "e-mail", False),
    ({"action": "type", "selector": "#t", "value": "+7 916 123-45-67"}, "phone", False),
    ({"action": "upload", "value": "C:\\\\Users\\\\ivan\\\\photo.jpg"}, "folder of your computer", False),
    ({"action": "type", "selector": "#q", "value": "lamp"}, "always the same: lamp", False)])
def test_what_is_found(step, part, stops):
    (number, text, stop), = review([{"action": "start"}, step])
    assert number == 1 and part in text and stop is stops


@pytest.mark.parametrize("step", [
    {"action": "type", "selector": "#password", "value": "{{password}}"}, {"action": "goto", "value": "https://shop.example/item/4111111111111112?page=2"},
    {"action": "extract_text", "selector": "[data-testid='price-token']", "to_var": "price"}, {"action": "sleep", "value": 5}, {"action": "type", "selector": "#a", "value": ""}])
def test_ordinary_steps_are_fine(step):
    assert review([step]) == []


def test_ready_scenarios_have_no_remarks():
    spec = importlib.util.spec_from_file_location("market_build", ROOT / "market/build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ready = module.scenarios()
    assert len(ready) > 5
    for row in ready:
        steps = row["definition"]["steps"] if "definition" in row else row["steps"]
        assert steps and review(steps) == [], row["title"]
