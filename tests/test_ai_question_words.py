"""A person allows only what is readable; the model hears whether a field took the text, never what is in it."""
import asyncio

import pytest

from app.services.ai_agent.actions import typed_note
from app.services.ai_agent.words import question

FIELDS = [{"text": "Имя", "selector": "#a", "type": "text"}, {"text": "Пароль", "selector": "#b", "type": "password"}]


@pytest.mark.parametrize("action, russian, english", [
    ({"name": "type", "index": 0, "text": "Иван"}, "Разрешить? Ввести «Иван» в поле «Имя»", "Allow this? Type “Иван” into the field “Имя”"),
    ({"name": "type", "index": 0, "text": "Иван", "submit": True}, "Разрешить? Ввести «Иван» в поле «Имя» и нажать Enter", "Allow this? Type “Иван” into the field “Имя” and press Enter"),
    ({"name": "type", "index": 1, "text": "secret"}, "Разрешить? Ввести пароль в поле «Пароль»", "Allow this? Type a password into the field “Пароль”"),
    ({"name": "click", "index": 0}, "Разрешить? Нажать «Имя»", "Allow this? Click “Имя”"),
    ({"name": "set_checked", "index": 0, "checked": False}, "Разрешить? Снять галочку «Имя»", "Allow this? Untick “Имя”"),
    ({"name": "press", "key": "Enter"}, "Разрешить? Нажать клавишу Enter", "Allow this? Press the key Enter")])
def test_the_question(action, russian, english):
    assert (question(action, FIELDS, "ru"), question(action, FIELDS, "en")) == (russian, english)


def test_the_whole_text_is_seen_before_it_is_allowed():
    text = "Переведите 100 рублей " * 9 + "на счёт 777"
    assert "на счёт 777" in question({"name": "type", "index": 0, "text": text}, FIELDS, "ru")


@pytest.mark.parametrize("held, told", [("Иван", "exactly"), ("Иван Иванович", "something else"), (None, "")])
def test_the_model_does_not_learn_what_is_in_the_field(held, told):
    class Page:
        def locator(self, _):
            return self

        async def input_value(self, timeout):
            if held is None:
                raise RuntimeError("not an input")
            return held
    note = asyncio.run(typed_note(Page(), {"name": "type", "index": 0, "text": "Иван"}, FIELDS))
    assert told in note and (note or not told) and "Иванович" not in note


def test_the_log_tells_each_thing_once():
    from app.services.ai_agent.words import line, phrase

    action = {"name": "type", "index": 0, "text": "Иван"}
    words = {language: phrase(action, FIELDS, language) for language in ("en", "ru")}
    events = [{"type": "action", "action": "type", "text": "type 'Иван' into 'Имя'", "words": words}, {"type": "approval", "text": "?"}, {"type": "resumed", "text": "Resuming"},
              {"type": "observation", "text": "type 'Иван' into 'Имя'"}, {"type": "action", "action": "done", "text": "done", "words": {"ru": ""}},
              {"type": "error", "text": "action failed: Locator.fill: Error: Element is hidden\nCall log: ..."}, {"type": "done", "text": "Форма заполнена."}]
    assert [text for text in (line(event, "ru") for event in events) if text] == ["Ввести «Иван» в поле «Имя»", "It did not work: Element is hidden", "Форма заполнена."]


def test_a_password_is_not_in_the_log():
    from app.services.ai_agent.words import phrase

    assert "secret" not in phrase({"name": "type", "index": 1, "text": "secret"}, FIELDS, "ru")


def test_a_failure_of_the_provider_is_not_blamed_on_the_internet_of_the_person():
    from app.services.ai_agent import providers

    assert providers.explain(RuntimeError('provider returned HTTP 503 {"error": 1}')) == providers.THEIR_TROUBLE
    assert providers.explain(RuntimeError("provider request failed: timed out")) == providers.NO_ANSWER


def test_the_end_of_a_very_long_text_is_never_hidden():
    said = question({"name": "type", "index": 0, "text": "слово " * 900 + "удалить всё"}, FIELDS, "ru")
    assert "удалить всё" in said and "не показано знаков" in said and len(said) < 1500
