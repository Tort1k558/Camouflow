"""News through the person's own bot; the key is never told in an error or a log."""
import time
from types import SimpleNamespace

import httpx
import pytest

from app.services import diagnostics, repeats, telegram

KEY = "123456789:" + "A" * 35


def answer(monkeypatch, data=None, error=None):
    asked = []

    def post(url, json, timeout):
        asked.append((url, json))
        if error:
            raise error
        return SimpleNamespace(json=lambda: data)
    monkeypatch.setattr(telegram.httpx, "post", post)
    return asked


def test_the_key_is_taken_out_of_the_message_of_botfather():
    assert telegram.key_of(f"Use this token to access the HTTP API:\n{KEY}\nKeep it secure") == KEY
    with pytest.raises(telegram.TelegramError):
        telegram.key_of("hello")


def test_only_the_last_private_chat_is_taken(monkeypatch):
    chats = [{"message": {"chat": {"id": 1, "type": "private", "first_name": "Old"}}}, {"message": {"chat": {"id": 5, "type": "private", "first_name": "Anna"}}}, {"message": {"chat": {"id": -9, "type": "group"}}}, {}]
    answer(monkeypatch, {"ok": True, "result": chats})
    assert telegram.find_chat(KEY) == ("5", "Anna")
    answer(monkeypatch, {"ok": True, "result": []})
    with pytest.raises(telegram.TelegramError, match="press Start"):
        telegram.find_chat(KEY)


@pytest.mark.parametrize("data, error, words", [
    ({"ok": False, "error_code": 401}, None, "does not know"), ({"ok": False, "error_code": 403}, None, "blocked"), ({"ok": False, "error_code": 400}, None, "refused"),
    (None, httpx.ConnectError(f"https://api.telegram.org/bot{KEY}/x"), "does not answer")])
def test_errors_are_ours_and_without_the_key(monkeypatch, data, error, words):
    answer(monkeypatch, data, error)
    with pytest.raises(telegram.TelegramError, match=words) as told:
        telegram.send(KEY, "5", "x")
    assert KEY not in str(told.value) and (told.value.__context__ is None or told.value.__suppress_context__)


def test_the_text_is_sent_as_it_is(monkeypatch):
    asked = answer(monkeypatch, {"ok": True, "result": {}})
    telegram.send(KEY, "5", "<b>Лавка</b> _x_")
    assert asked[0][1]["text"] == "<b>Лавка</b> _x_" and "parse_mode" not in asked[0][1]


def test_the_key_does_not_get_into_a_report():
    for text in (f"POST https://api.telegram.org/bot{KEY}/sendMessage", f"key {KEY} saved", KEY):
        assert KEY not in diagnostics.redact(text) and "A" * 30 not in diagnostics.redact(text)


def test_a_long_failure_is_told_once_and_again_after_it_worked(tmp_path):
    store = repeats.Repeats(tmp_path / "r.json")
    row = store.add("local", "S", ["A", "B"], {}, 60)["id"]
    told = [store.failed(row, "A", "down"), store.failed(row, "A", "down"), store.failed(row, "B", "down")]
    store.done(row, time.time(), True)
    told.append(store.failed(row, "A", "down"))
    store.worked(row, "A")
    told.append(store.failed(row, "A", "down"))
    assert told == [True, False, True, False, True]


@pytest.mark.parametrize("code, words", [(409, "Another program"), (429, "wait")])
def test_a_bot_in_use_is_told(monkeypatch, code, words):
    answer(monkeypatch, {"ok": False, "error_code": code})
    with pytest.raises(telegram.TelegramError, match=words):
        telegram.find_chat(KEY)


@pytest.mark.parametrize("name, wanted", [("anna_news_bot", "anna_news_bot"), ("../evil?x=1", ""), (None, "")])
def test_only_a_plain_name_gets_into_the_link(monkeypatch, name, wanted):
    answer(monkeypatch, {"ok": True, "result": {"username": name}})
    assert telegram.bot_name(KEY) == wanted


def test_a_word_that_sticks_to_the_key_is_left_out():
    assert telegram.key_of(f"HTTP API:{KEY}Keep your token secure") == KEY
    assert telegram.key_of("123456789:" + "b" * 40) == "123456789:" + "b" * 40  # another shape of a key is taken as it is
