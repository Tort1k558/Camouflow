"""A list of names with reasons is read in one language."""
from app.ui.language import Catalog

WORDS = Catalog({"Not archived: {} of {}. Why: {}": "Не вышло: {} из {}. Почему: {}", "No space": "Нет места", "Busy for {} minutes": "Занят {} мин"})


def test_every_reason_of_the_list():
    said = WORDS.message("Not archived: 1 of 4. Why: A: No space; Shop: Berlin: Busy for 5 minutes; C: something new...")
    assert said == "Не вышло: 1 из 4. Почему: A: Нет места; Shop: Berlin: Занят 5 мин; C: something new..."


def test_a_single_reason_and_plain_text_stay_as_they_were():
    assert WORDS.message("Not archived: 1 of 4. Why: No space") == "Не вышло: 1 из 4. Почему: Нет места"
    assert WORDS.message("Not archived: 1 of 4. Why: a: b; c") == "Не вышло: 1 из 4. Почему: a: b; c"
