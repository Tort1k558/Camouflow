"""An action of the assistant as a person reads it before allowing it."""

from __future__ import annotations

import re
from typing import Any, Dict, List

_WORDS = {
    "en": {"ask": "Allow this? {}", "goto": "Open {}", "click": "Click “{}”", "type": "Type “{}” into the field “{}”", "password": "Type a password into the field “{}”",
           "enter": " and press Enter", "select": "Choose “{}” in “{}”", "on": "Tick “{}”", "off": "Untick “{}”", "press": "Press the key {}", "more": "[{} letters in the middle are not shown]",
           "down": "Look further down", "up": "Look further up", "wait": "Wait {} s", "table": "Take the table from the page", "text": "Take a text from the page", "find": "Look for “{}”"},
    "ru": {"ask": "Разрешить? {}", "goto": "Открыть {}", "click": "Нажать «{}»", "type": "Ввести «{}» в поле «{}»", "password": "Ввести пароль в поле «{}»",
           "enter": " и нажать Enter", "select": "Выбрать «{}» в списке «{}»", "on": "Поставить галочку «{}»", "off": "Снять галочку «{}»", "press": "Нажать клавишу {}", "more": "[в середине не показано знаков: {}]",
           "down": "Посмотреть ниже", "up": "Посмотреть выше", "wait": "Подождать {} с", "table": "Забрать таблицу со страницы", "text": "Забрать текст со страницы", "find": "Найти на странице «{}»"},
}


def _short(text: Any, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _whole(text: Any, limit: int, more: str) -> str:
    """What is cut off is counted: something dangerous could stand at the end."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit * 2 // 3] + "… " + text[-limit // 3:] + " " + more.format(len(text) - limit)


def phrase(action: Dict[str, Any], elements: List[Dict[str, Any]], language: str = "en") -> str:
    """The text to be typed is shown whole up to 1200 letters, and the end of it always: nobody should allow what is not seen."""
    say, name = _WORDS.get(language, _WORDS["en"]), action["name"]
    element = elements[action["index"]] if "index" in action and action["index"] < len(elements) else {}
    label = _short(element.get("text") or element.get("selector") or "?", 80)
    if name == "goto":
        words = say["goto"].format(_short(action["url"], 300))
    elif name == "click":
        words = say["click"].format(label)
    elif name == "type":
        words = say["password"].format(label) if element.get("type") == "password" else say["type"].format(_whole(action["text"], 1200, say["more"]), label)
        words += say["enter"] if action.get("submit") else ""
    elif name == "select_option":
        words = say["select"].format(_short(action["value"], 200), label)
    elif name == "set_checked":
        words = say["on" if action["checked"] else "off"].format(label)
    elif name == "press":
        words = say["press"].format(_short(action["key"], 40))
    elif name == "scroll":
        words = say["down" if action["direction"] == "down" else "up"]
    elif name == "wait":
        words = say["wait"].format(f"{action['seconds']:g}")
    elif name == "extract":
        words = say["table" if action["format"] == "table" else "text"]
    elif name == "find":
        words = say["find"].format(_short(action["text"], 80))
    elif name == "ask_user":
        words = str(action["question"])
    else:
        words = ""
    return words


def question(action: Dict[str, Any], elements: List[Dict[str, Any]], language: str = "en") -> str:
    return _WORDS.get(language, _WORDS["en"])["ask"].format(phrase(action, elements, language))


def line(event: Dict[str, Any], language: str = "en") -> str:
    """One line of the log, or nothing: a question, its answer and what was done repeat the action before them."""
    kind, text = event.get("type"), str(event.get("text") or "")
    if kind == "action":
        return (event.get("words") or {}).get(language) or ("" if event.get("action") == "done" else text)
    if kind in ("approval", "resumed", "observation", "output", "end"):
        return ""
    if kind == "error" and text.startswith("action failed: "):
        reason = re.sub(r"^(?:\w+\.\w+: )?(?:Error: )?", "", text[len("action failed: "):].splitlines()[0] if text[len("action failed: "):] else "")
        return "It did not work: " + reason
    return text
