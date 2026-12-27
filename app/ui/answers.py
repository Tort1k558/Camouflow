"""Answers of the ready scenarios in words. Files keep IN and OUT: formulas and scripts read them.

Only where the meaning is known: in a table of a person IN may be India.
"""

from __future__ import annotations

import re

_SIGNED = {"IN": "Signed in", "OUT": "Sign in again", "PAGE DID NOT OPEN": "The page did not open"}
_FOUND = {"FOUND": "On the page", "MISSING": "Not on the page"}
BY_SCENARIO = {"See which profiles are still signed in": _SIGNED, "Find a phrase on a page": _FOUND, "Check that a site works": {"OK": "Works", "PROBLEM": "Does not work"}}
BY_COLUMN = {"Sign-in": _SIGNED, "State": {**_FOUND, "PROBLEM": "Does not work"}}


def in_words(scenario: str, text: str, translate=str) -> str:
    """`text` is an answer, or "profile: answer"; its parts are divided by a dot in the middle."""
    known = BY_SCENARIO.get(scenario)
    if not known or not text:
        return text
    return re.sub(r"(^|: | · )(" + "|".join(map(re.escape, known)) + r")(?= · |$)", lambda found: found[1] + translate(known[found[2]]), text, count=1)


def cell_in_words(column: str, text: str, translate=str) -> str:
    word = BY_COLUMN.get(column, {}).get(text)
    return translate(word) if word else text
