"""Countries of proxies in Russian: by the code and by the names of the services, and nothing else is changed."""
from pathlib import Path

import pytest

from app.core.locale_mapping import COUNTRY_TO_LOCALE
from app.ui.language import countries, place_in

HERE = Path(__file__).resolve().parents[1] / "app/qml/i18n"


@pytest.mark.parametrize("text,shown", [("Germany", "Германия"), ("Berlin, Germany", "Berlin, Германия"), ("New York, US", "New York, США"), ("Turkey", "Турция"), ("Czech Republic", "Чехия"),
                                        ("Atlantis", "Atlantis"), ("", ""), ("Washington, D.C., United States", "Washington, D.C., США")])
def test_the_country_only(text, shown):
    assert place_in(HERE, text, "ru") == shown and place_in(HERE, text, "en") == text


def test_every_country_that_the_program_knows_has_a_name():
    names = countries(HERE, "ru")
    assert [code for code in COUNTRY_TO_LOCALE if len(code) == 2 and code not in names] == []
