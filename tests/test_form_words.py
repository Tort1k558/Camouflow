import pytest

from app.services.form_words import _CITIES, _LANGUAGES, language_tag, time_zone, zones_of_browsers


@pytest.mark.parametrize("said, zone", [("Москва", "Europe/Moscow"), ("moscow", "Europe/Moscow"), ("europe/moscow", "Europe/Moscow"), ("New York", "America/New_York"), ("Екатеринбург", "Asia/Yekaterinburg"),
                                        ("Europe/Warsaw", "Europe/Warsaw"), ("UTC", "UTC"), ("UTC+3", ""), ("GMT+3", ""), ("где-то", ""), ("", "")])
def test_a_city_is_enough(said, zone):
    assert time_zone(said) == zone


def test_every_zone_of_the_list_exists():
    assert not [city for city, zone in _CITIES.items() if zone not in zones_of_browsers()]


@pytest.mark.parametrize("said, tag", [("русский", "ru-RU"), ("Russian", "ru-RU"), ("ru_RU", "ru-RU"), ("RU", "ru"), ("en-us", "en-US"), ("zh-Hant-TW", "zh-Hant-TW"), ("мой язык", ""), ("", "")])
def test_a_language_in_words(said, tag):
    assert language_tag(said) == tag


def test_the_words_of_languages_do_not_repeat():
    words = " ".join(_LANGUAGES.values()).split()
    assert len(words) == len(set(words))
