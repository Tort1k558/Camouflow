"""What the check of a profile has to say: where sites see it, and what does not fit together.  No browser and no network here."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List

from PyQt6.QtCore import QDateTime, QTimeZone

KIND = 2  # of the fingerprint below; those of older versions are not compared with it

SITES = "Test sites did not open. Check the internet or the proxy"
CLOCK = "The clock of the browser is not that of the place where sites see it. In the settings of the profile leave the time zone empty"
LANGUAGE = "Proxy country does not match browser locale"
ANOTHER = "Sites see another address than the one of the proxy. It happens when the proxy changes it by itself"
WEBRTC = "WebRTC exposes a local host candidate"
CHANGED = "Browser fingerprint changed since the last health check"
SETTINGS = "The browser has not applied some settings of the profile. Look them through"
PLACE = "Proxy geo lookup failed"
_LANGUAGES = {"RU": "ru", "DE": "de", "FR": "fr", "JP": "ja"}


def zone_of(geo: Dict[str, Any]) -> str:
    zone = geo.get("timezone")
    return str((zone.get("id") if isinstance(zone, dict) else zone) or "")


def address_of(geo: Dict[str, Any]) -> str:
    return str(geo.get("ip") or geo.get("query") or "")


def place_of(geo: Dict[str, Any]) -> str:
    """"Kazan, Russia"; the country alone when the service does not tell the city."""
    return ", ".join(part for part in (str(geo.get("city") or ""), str(geo.get("country") or geo.get("country_code") or "")) if part)


def same_clock(one: str, other: str) -> bool:
    """Is it the same time there now? True when one of the zones is not known."""
    zones = [QTimeZone(name.encode("ascii", "ignore")) for name in (one, other)]
    now = QDateTime.currentDateTimeUtc()
    return not one or not other or not all(zone.isValid() for zone in zones) or zones[0].offsetFromUtc(now) == zones[1].offsetFromUtc(now)


def fingerprint(signals: Dict[str, Any]) -> str:
    """Only what belongs to the computer: a new version of the browser or another proxy is not another person."""
    kept = {key: signals.get(key) for key in ("hardwareConcurrency", "platform", "screen", "webgl")}
    return hashlib.sha256(json.dumps(kept, sort_keys=True).encode("utf-8")).hexdigest()


def remarks(signals: Dict[str, Any], geo: Dict[str, Any], browser_ip: str, opened: bool, candidates: List[Any], proxied: bool,
            settings: Dict[str, Any], previous: Any) -> List[str]:
    found = []
    zone, language = str(signals.get("timezone") or ""), str(signals.get("language") or "").lower()
    wanted = str(settings.get("locale") or "").lower()
    if (signals.get("native") or {}).get("mismatches"):
        found.append(SETTINGS)
    elif wanted and language and not language.startswith(wanted.split("-")[0]):
        found.append("Configured locale does not match browser language")
    elif settings.get("timezone") and not same_clock(str(settings["timezone"]), zone):
        found.append("Configured timezone does not match browser timezone")
    if not browser_ip and not opened:
        found.append(SITES)
    elif proxied and not geo.get("country_code"):
        found.append(PLACE)
    if proxied and browser_ip and address_of(geo) and browser_ip != address_of(geo) and (":" in browser_ip) == (":" in address_of(geo)):
        found.append(ANOTHER)
    if not same_clock(zone, zone_of(geo)):
        found.append(CLOCK)
    expected = _LANGUAGES.get(str(geo.get("country_code") or "").upper())
    if proxied and expected and language and not language.startswith(expected):
        found.append(LANGUAGE)
    # xxxxxxxx.local is a made-up name, which tells nothing
    if proxied and any(" typ host " in str(one) and ".local " not in str(one) for one in candidates):
        found.append(WEBRTC)
    if isinstance(previous, dict) and previous.get("fingerprint_kind") == KIND and previous.get("fingerprint") and previous["fingerprint"] != fingerprint(signals):
        found.append(CHANGED)
    return found


def for_team(report: Dict[str, Any]) -> Dict[str, Any]:
    """What the server of a team may keep. The address, the place and the clock of a person stay on this computer: without
    a proxy the check sees exactly them. Addresses told by WebRTC are never sent."""
    kept = {key: report[key] for key in ("checked_at", "status", "warnings", "fingerprint", "fingerprint_kind", "history") if key in report}
    if report.get("proxied"):
        kept["geo"] = report.get("geo") or {}
    return kept
