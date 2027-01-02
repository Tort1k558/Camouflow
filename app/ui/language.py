"""The language of the interface. English is the source; other languages are catalogs in app/qml/i18n.

QML texts are marked with qsTr() (scripts/mark_texts.py). Messages made in Python are translated
where they are shown, by the same catalog: "Deleted {} profiles" there matches any number.
Logs, scenario files and the API stay in English.
"""

from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QLocale, QObject, QTranslator, pyqtProperty, pyqtSignal, pyqtSlot

from app.ui.answers import cell_in_words, in_words
from app.ui.explain_error import explain

LOGGER = logging.getLogger(__name__)
LANGUAGES = {"en": "English", "ru": "Русский"}
SETTING = "interface_language"
# Forms for 1, 2 and 5 things.
COUNTED = {
    "ru": {"profile": ("профиль", "профиля", "профилей"), "row": ("строка", "строки", "строк"), "column": ("столбец", "столбца", "столбцов"), "address": ("адрес", "адреса", "адресов"),
           "step": ("шаг", "шага", "шагов"), "download": ("скачивание", "скачивания", "скачиваний")},
}


def took(seconds: str, language: str) -> str:
    """How long a run took: "1.6s" from the queue as 1,6 с; an hour is not told in seconds."""
    try:
        value = float(str(seconds).rstrip("s"))
    except ValueError:
        return str(seconds)
    ru = language == "ru"
    if value < 60:
        return f"{value:.1f}".replace(".", "," if ru else ".") + (" с" if ru else " s")
    minutes = int(value // 60)
    if minutes < 60:
        return f"{minutes} " + ("мин" if ru else "min") + f" {int(value % 60)} " + ("с" if ru else "s")
    return f"{minutes // 60} " + ("ч" if ru else "h") + f" {minutes % 60} " + ("мин" if ru else "min")


def counted(number: int, word: str, language: str) -> str:
    """5 profiles, 5 профилей."""
    forms = COUNTED.get(language, {}).get(word)
    if forms is None:
        return f"{number} {word}" + ("" if number == 1 else "es" if word.endswith("s") else "s")
    last, tens = abs(number) % 10, abs(number) % 100
    return f"{number} " + (forms[0] if last == 1 and tens != 11 else forms[1] if 2 <= last <= 4 and not 12 <= tens <= 14 else forms[2])


class Catalog:
    def __init__(self, texts: dict[str, str]) -> None:
        self.exact = {source: text for source, text in texts.items() if text and text != source}
        patterns = []
        for source, text in self.exact.items():
            parts = source.split("{}")
            # A pattern without enough fixed words would catch unrelated messages.
            if len(parts) > 1 and sum(len(part.strip()) for part in parts) >= 6 and text.count("{}") == len(parts) - 1:
                patterns.append((sum(map(len, parts)), re.compile("(.*?)".join(map(re.escape, parts)) + r"\Z", re.DOTALL), text))
        self._patterns = [(pattern, text) for _, pattern, text in sorted(patterns, key=lambda row: -row[0])]
        self.message = lru_cache(maxsize=2000)(self._message)

    def _reasons(self, text: str) -> str:
        """Names with a reason each: "A: no space; B: busy". A name may have a colon in it, and the list may be cut with dots."""
        cut = "..." if text.endswith("...") else ""
        parts = text.removesuffix("...").split("; ")
        for index, part in enumerate(parts):
            for end in re.finditer(": ", part):
                reason = self.message(part[end.end():])
                if reason != part[end.end():]:
                    parts[index] = part[:end.end()] + reason
                    break
        return "; ".join(parts) + cut

    def _message(self, text: str) -> str:
        found = self.exact.get(text)
        if found is not None:
            return found
        step = re.fullmatch(r"Step (\d+): (.*)", text, re.DOTALL)
        if step and "Step {}: {}" in self.exact:  # too short for a pattern, but the number makes it certain
            return self.exact["Step {}: {}"].format(step[1], self.message(step[2]))
        log = re.fullmatch(r"(Scenario|Task) (.+?) (stopped at step|step|ended at step|failed in profile) (.+)", text, re.DOTALL)
        if log:  # the log names scenarios; a short pattern such as "Scenario {} not found" would take the whole line for a name
            whole = f"{log[1]} {{}} {log[3]} {{}}"
            number, colon, reason = log[4].partition(": ") if log[3] in ("stopped at step", "step") else (log[4], "", "")
            target = self.exact.get(whole + (": {}" if colon else ""))
            if target:
                return target.format(self.exact.get("scenario:" + log[2], log[2]), number, self.message(reason))
        if text.startswith("Cannot start ") and "Cannot start {}: {}" in self.exact:  # a name may have a colon in it
            for end in re.finditer(": ", text):
                reason = self.message(text[end.end():])
                if reason != text[end.end():]:
                    return self.exact["Cannot start {}: {}"].format(text[len("Cannot start "):end.start()], reason)
        for pattern, target in self._patterns:
            match = pattern.match(text)
            if match:
                # The end of a message is often another message, such as a reason.
                values = [self.exact.get(value, value) for value in match.groups()]
                if values and match[match.lastindex] != text:
                    last = match[match.lastindex]
                    values[-1] = self.message(last)
                    if values[-1] == last:
                        values[-1] = self._reasons(last)
                for value in values:
                    target = target.replace("{}", value.replace("{}", "\0"), 1)
                return target.replace("\0", "{}")
        return text


def load_catalog(language: str, directory: Path) -> Catalog | None:
    if language not in LANGUAGES or language == "en":
        return None
    try:
        texts = json.loads((directory / f"{language}.json").read_text(encoding="utf-8"))
        return Catalog({str(source): str(text) for source, text in texts.items()})
    except (OSError, ValueError, AttributeError) as error:
        LOGGER.error("The %s interface could not be loaded: %s", language, type(error).__name__)
        return None


@lru_cache(maxsize=None)
def countries(directory: Path, language: str) -> dict[str, str]:
    """Names by code and by the English name; empty when the language has no list."""
    try:
        return json.loads((directory / f"countries.{language}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def place_in(directory: Path, text: str, language: str) -> str:
    """"Berlin, Germany" with the country in this language. Cities stay as the service has written them."""
    city, comma, country = text.rpartition(", ")
    return city + comma + countries(directory, language).get(country, country)


class _Translator(QTranslator):
    def __init__(self, catalog: Catalog, parent=None) -> None:
        super().__init__(parent)
        self._texts = catalog.exact

    def translate(self, context, source, disambiguation=None, n=-1):  # noqa: ARG002
        return self._texts.get(source)  # None lets Qt use the source text; "" would show nothing

    def isEmpty(self) -> bool:  # noqa: N802
        return False


def translated_details(text: str, catalog) -> str:
    words = catalog.exact
    facts, *outputs = text.split("\n\n")
    rows = [line.partition(":") for line in facts.split("\n")]
    labels = [words.get(label, label) for label, _, _ in rows]
    width = max(map(len, labels)) + 2
    lines = []
    for (label, colon, value), shown in zip(rows, labels):
        value = value.strip()
        lines.append(f"{shown + ':':<{width}}{catalog.message(value) if label in ('Result', 'Error') else value}" if colon else label)
    parts = ["\n".join(lines)]
    for output in outputs:
        title, line_end, rest = output.partition(":\n")
        parts.append(words.get(title, title) + line_end + rest)
    return "\n\n".join(parts)


def system_language() -> str:
    """The language of Windows, unless CAMOUFLOW_LANGUAGE names one (checks and screenshots use it)."""
    asked = os.environ.get("CAMOUFLOW_LANGUAGE", "")
    if asked in LANGUAGES:
        return asked
    return "ru" if QLocale.system().language() in (QLocale.Language.Russian, QLocale.Language.Belarusian, QLocale.Language.Kazakh) else "en"


def chosen_language() -> str:
    from app.storage.db import db_get_setting

    saved = str(db_get_setting(SETTING) or "")
    return saved if saved in LANGUAGES else system_language()


class LanguageBridge(QObject):
    changed = pyqtSignal()

    def __init__(self, engine, directory: Path, parent=None) -> None:
        super().__init__(parent)
        self._engine, self._directory = engine, directory
        self._translator: _Translator | None = None
        self._catalog: Catalog | None = None
        self._language = "en"
        self._use(chosen_language())

    def _use(self, language: str) -> None:
        if self._translator is not None:
            QCoreApplication.removeTranslator(self._translator)
            self._translator = None
        self._catalog = load_catalog(language, self._directory)
        self._language = language if self._catalog is not None else "en"
        if self._catalog is not None:
            self._translator = _Translator(self._catalog, self)
            QCoreApplication.installTranslator(self._translator)

    @pyqtProperty(str, notify=changed)
    def current(self) -> str:
        return self._language

    @pyqtProperty("QVariantList", constant=True)
    def choices(self) -> list:
        return [{"code": code, "name": name} for code, name in LANGUAGES.items()]

    @pyqtSlot(str)
    def choose(self, language: str) -> None:
        if language not in LANGUAGES or language == self._language:
            return
        from app.storage.db import db_set_setting

        db_set_setting(SETTING, language)
        self._use(language)
        self._engine.retranslate()
        self.changed.emit()

    @pyqtSlot(str, result=str)
    def message(self, text: str) -> str:
        text = explain(text) if text else text
        return self._catalog.message(text) if self._catalog is not None and text else text

    @pyqtSlot(int, str, str, result=str)
    def counted(self, number: int, word: str, language: str) -> str:
        """`language` is passed by QML so that the text is made again when the language changes."""
        return counted(number, word, language)

    @pyqtSlot("QVariant", str, result=str)
    def shown(self, text, language: str) -> str:  # noqa: ARG002
        """A label or message made in Python; never used for names and notes of people."""
        return self.message("" if text is None else str(text))

    @pyqtSlot("QVariant", str, result=str)
    def role(self, text, language: str) -> str:  # noqa: ARG002
        """A role in a team. It has its own key: a person called admin keeps the name."""
        text = "" if text is None else str(text)
        return self._catalog.exact.get("role:" + text, text) if self._catalog is not None else text

    @pyqtSlot(str, str, result=str)
    def took(self, seconds: str, language: str) -> str:
        return took(seconds, language)

    @pyqtSlot("QVariant", str, result=str)
    def lines(self, text, language: str) -> str:
        """Several messages, one in a line."""
        return "\n".join(self.shown(line, language) for line in ("" if text is None else str(text)).split("\n"))

    @pyqtSlot("QVariant", str, result=str)
    def scenario(self, text, language: str) -> str:  # noqa: ARG002
        """Texts of the ready scenarios. They have their own keys: a scenario that a person called Profiles keeps its name."""
        text = "" if text is None else str(text)
        return self._catalog.exact.get("scenario:" + text, text) if self._catalog is not None else text

    @pyqtSlot("QVariant", str, result=str)
    def place(self, text, language: str) -> str:
        """Where an address is. Countries have their own list: a profile called Chad keeps its name."""
        return place_in(self._directory, "" if text is None else str(text), language)

    def _answer(self, word: str) -> str:
        return self._catalog.exact.get("answer:" + word, word) if self._catalog is not None else word

    @pyqtSlot(str, "QVariant", str, result=str)
    def answer(self, scenario: str, text, language: str) -> str:  # noqa: ARG002
        return in_words(scenario, "" if text is None else str(text), self._answer)

    @pyqtSlot("QVariant", "QVariant", str, result=str)
    def cell(self, column, text, language: str) -> str:  # noqa: ARG002
        return cell_in_words("" if column is None else str(column), "" if text is None else str(text), self._answer)

    @pyqtSlot(str, str, result=str)
    def details(self, text: str, language: str) -> str:  # noqa: ARG002
        """The facts about a run: labels are translated, names and program output are not."""
        return translated_details(text, self._catalog) if self._catalog is not None else text
