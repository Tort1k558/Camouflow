"""The market does not offer categories with nothing in them."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.ui.bridge.scenarios import MARKET_CATEGORIES, ScenariosBridge


@pytest.mark.parametrize("filled, chosen, shown", [
    ({"QA", "Utility"}, "All", ["All", "QA", "Utility"]),
    ({"QA"}, "Ads", ["All", "Ads", "QA"]),  # the chosen one stays, or nothing would show what is chosen
    (set(), "All", MARKET_CATEGORIES),  # not loaded yet
])
def test_only_filled_categories_are_shown(filled, chosen, shown):
    model = Mock()
    ScenariosBridge._refresh_market_categories_model(SimpleNamespace(_market_categories_model=model, _market_category=chosen, _market_filled=filled))
    rows = model.set_rows.call_args.args[0]
    assert [row["name"] for row in rows] == list(shown) and [row["name"] for row in rows if row["selected"]] == [chosen]
