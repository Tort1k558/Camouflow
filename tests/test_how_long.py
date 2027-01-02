import pytest

from app.ui.language import took


@pytest.mark.parametrize("given, russian, english", [("1.6s", "1,6 с", "1.6 s"), ("59.9s", "59,9 с", "59.9 s"), ("61.0s", "1 мин 1 с", "1 min 1 s"),
                                                    ("3600.0s", "1 ч 0 мин", "1 h 0 min"), ("5432.1s", "1 ч 30 мин", "1 h 30 min"), ("—", "—", "—"), ("", "", "")])
def test_how_long_a_run_took(given, russian, english):
    assert (took(given, "ru"), took(given, "en")) == (russian, english)
