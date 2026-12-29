"""Search of ready scenarios by their Russian texts, which the server does not have."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from app.ui.language import load_catalog

CATALOGS = Path(__file__).resolve().parents[1] / "qml" / "i18n"


def translated_query(query: str) -> bool:
    """The server knows English texts; anything else is looked for here."""
    return not query.isascii()


def _stem(word: str) -> str:
    """Without the ending, so that "цена" also finds "цену" and "ценой"."""
    return re.sub(r"(?<=[а-я]{3})[аеиоуыьюяйм]{1,2}$", "", word)


def matching(rows: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    """Scenarios that contain every word of the query in their own or translated texts."""
    catalog = load_catalog("ru", CATALOGS)
    # Only beginnings of words: "цена" is also inside "сценарий".
    words = [re.compile(r"(?<!\w)" + re.escape(_stem(word))) for word in query.casefold().replace("ё", "е").split()]

    def text(row: Dict[str, Any]) -> str:
        own = [str(row.get(key) or "") for key in ("title", "description", "category")]
        own += [str(tag) for tag in row.get("tags") or []]
        shown = [catalog.exact.get(prefix + part, "") for part in own if part for prefix in ("scenario:", "")] if catalog else []
        return " ".join(own + shown).casefold().replace("ё", "е")
    return [row for row in rows if isinstance(row, dict) and all(word.search(text(row)) for word in words)]


FIRST = ("Save a table from a page", "Watch a price", "See which profiles are still signed in", "Find a phrase on a page")
ENOUGH = 50  # downloads of all scenarios together: fewer say nothing about what is popular


def useful_first(rows: list) -> list:
    """The popular ones. While hardly anything has been downloaded, those that most people come for stand first."""
    if sum(int(row.get("downloads") or 0) for row in rows) >= ENOUGH:
        return rows
    place = {title: number for number, title in enumerate(FIRST)}
    return sorted(rows, key=lambda row: place.get(str(row.get("title") or ""), len(FIRST)))
