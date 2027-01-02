"""A time zone and a language as people write them, turned into what browsers know."""

from __future__ import annotations

import re
from functools import lru_cache

from PyQt6.QtCore import QTimeZone

_CITIES = {
    "москва": "Europe/Moscow", "мск": "Europe/Moscow", "msk": "Europe/Moscow", "санкт-петербург": "Europe/Moscow", "спб": "Europe/Moscow", "питер": "Europe/Moscow",
    "казань": "Europe/Moscow", "нижний новгород": "Europe/Moscow", "краснодар": "Europe/Moscow", "сочи": "Europe/Moscow", "калининград": "Europe/Kaliningrad", "самара": "Europe/Samara",
    "саратов": "Europe/Saratov", "волгоград": "Europe/Volgograd", "екатеринбург": "Asia/Yekaterinburg", "челябинск": "Asia/Yekaterinburg", "уфа": "Asia/Yekaterinburg", "пермь": "Asia/Yekaterinburg",
    "омск": "Asia/Omsk", "новосибирск": "Asia/Novosibirsk", "томск": "Asia/Tomsk", "красноярск": "Asia/Krasnoyarsk", "иркутск": "Asia/Irkutsk", "якутск": "Asia/Yakutsk",
    "владивосток": "Asia/Vladivostok", "хабаровск": "Asia/Vladivostok", "магадан": "Asia/Magadan", "минск": "Europe/Minsk", "киев": "Europe/Kyiv", "варшава": "Europe/Warsaw",
    "берлин": "Europe/Berlin", "лондон": "Europe/London", "париж": "Europe/Paris", "мадрид": "Europe/Madrid", "рим": "Europe/Rome", "прага": "Europe/Prague", "рига": "Europe/Riga",
    "вильнюс": "Europe/Vilnius", "таллин": "Europe/Tallinn", "хельсинки": "Europe/Helsinki", "амстердам": "Europe/Amsterdam", "стамбул": "Europe/Istanbul", "алматы": "Asia/Almaty",
    "астана": "Asia/Almaty", "ташкент": "Asia/Tashkent", "тбилиси": "Asia/Tbilisi", "ереван": "Asia/Yerevan", "баку": "Asia/Baku", "дубай": "Asia/Dubai", "нью-йорк": "America/New_York",
    "лос-анджелес": "America/Los_Angeles", "чикаго": "America/Chicago"}
_LANGUAGES = {
    "ru-RU": "русский russian рус", "en-US": "английский english англ", "uk-UA": "украинский ukrainian", "be-BY": "белорусский belarusian", "kk-KZ": "казахский kazakh", "pl-PL": "польский polish",
    "de-DE": "немецкий german deutsch", "fr-FR": "французский french", "es-ES": "испанский spanish", "it-IT": "итальянский italian", "tr-TR": "турецкий turkish", "pt-BR": "португальский portuguese"}
_BY_WORD = {word: tag for tag, words in _LANGUAGES.items() for word in words.split()}


@lru_cache(maxsize=1)
def zones_of_browsers() -> frozenset:
    """From Qt, as the engine checks them; the built program has no list of Python. Qt also knows UTC+3, browsers do not."""
    return frozenset(zone for zone in (bytes(one).decode() for one in QTimeZone.availableTimeZoneIds()) if "/" in zone and not zone.startswith("Etc/") or zone == "UTC")


def time_zone(text: str) -> str:
    """Europe/Moscow for Москва, Moscow and europe/moscow; empty when it is not clear. An offset such as UTC+3 fits many countries."""
    said = " ".join(str(text or "").split())
    zones = zones_of_browsers()
    if said in zones:
        return said
    known = _CITIES.get(said.lower().replace("ё", "е"))
    if known:
        return known
    wanted = said.lower().replace(" ", "_")
    whole = [zone for zone in zones if zone.lower() == wanted]
    cities = [zone for zone in zones if re.match(r"(?:Europe|Asia|America|Africa|Australia|Pacific|Atlantic|Indian)/", zone) and zone.rsplit("/", 1)[1].lower() == wanted]
    found = whole or cities
    return found[0] if len(found) == 1 else ""


def language_tag(text: str) -> str:
    """ru-RU for русский, Russian and ru_RU; empty when it is not a language."""
    said = str(text or "").strip()
    known = _BY_WORD.get(said.lower())
    if known:
        return known
    parts = said.replace("_", "-").split("-")
    if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", "-".join(parts)):
        return ""
    if len(parts) > 1 and len(parts[-1]) == 2:
        parts[-1] = parts[-1].upper()
    return "-".join([parts[0].lower(), *parts[1:]])
