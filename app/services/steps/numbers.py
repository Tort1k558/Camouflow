"""Read a number from text the way it appears on a page: "€1,299.00", "1 299,50 zł", "-15%"."""

from __future__ import annotations

import re

# Shops part thousands with different spaces: Ozon with a thin one, Yandex Market with one sixth of an em.
_SPACES = r" \u00a0\u2000-\u200a\u202f\u205f\u3000"
_NUMBER = re.compile(rf"[-\u2212]?\s?\d(?:[\d.,'\u2019{_SPACES}]*\d)?")


def _plain(token: str) -> str:
    token = re.sub(rf"[{_SPACES}'\u2019]", "", token.replace("\u2212", "-"))
    dot, comma = token.rfind("."), token.rfind(",")
    if dot >= 0 and comma >= 0:  # the later one separates the fraction
        thousands = "," if dot > comma else "."
        return token.replace(thousands, "").replace(",", ".")
    separator = "." if dot >= 0 else ","
    parts = token.split(separator)
    # "1,299" and "1.299.000" are thousands; "0.125" and "12,5" are fractions.
    grouped = len(parts) > 1 and all(len(part) == 3 for part in parts[1:]) and parts[0].lstrip("-") not in ("", "0")
    return "".join(parts) if grouped or len(parts) > 2 else ".".join(parts)


def read_number(text: object) -> float:
    """The only number in the text. ValueError explains what is wrong."""
    text = str(text or "").strip()
    try:
        return float(text)
    except ValueError:
        pass
    found = _NUMBER.findall(text)
    if not found:
        raise ValueError(f'there is no number in "{text[:60]}"')
    if len(found) > 1:
        raise ValueError(f'"{text[:60]}" contains several numbers; choose a more exact element')
    return float(_plain(found[0]))
