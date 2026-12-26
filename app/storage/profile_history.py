"""What happened to a profile: openings with the address sites saw, and changes of proxy, tag, browser and settings.

One line for an event in the folder of the profile, so it moves, is deleted and comes back together with it.
Passwords, cookies and values of variables are never written, only the names of what has changed.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple

LOGGER = logging.getLogger(__name__)
FILE = "camouflow-history.jsonl"
KEEP, TRIM_AT = 2000, 700_000  # events, bytes
_ENGINES = {"camoufox": "Camoufox", "cloakbrowser": "CloakBrowser", "native": "Glint"}


def write(folder: Path, kind: str, **values: Any) -> None:
    """Never raises: a full disk must not stop a browser."""
    try:
        path = Path(folder) / FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps({"time": int(time.time()), "kind": kind, **values}, ensure_ascii=False) + "\n")
        if path.stat().st_size > TRIM_AT:
            lines = path.read_text(encoding="utf-8").splitlines()[-KEEP:]
            temporary = path.with_suffix(".tmp")
            temporary.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            temporary.replace(path)
    except (OSError, ValueError) as error:
        LOGGER.warning("The history of a profile was not written: %s", type(error).__name__)


def read(folder: Path) -> List[Dict[str, Any]]:
    """Oldest first; damaged lines are skipped."""
    events = []
    try:
        for line in (Path(folder) / FILE).read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                event = json.loads(line)
                if isinstance(event, dict) and isinstance(event.get("time"), int) and isinstance(event.get("kind"), str):
                    events.append(event)
            except ValueError:
                continue
    except OSError:
        pass
    return events


def proxy_of(account: Mapping[str, Any]) -> str:
    """The proxy without its password. The login stays: providers put the session or the country there."""
    host, port = str(account.get("proxy_host") or ""), account.get("proxy_port")
    if not host or not port:
        return ""
    user = str(account.get("proxy_user") or "")
    return f"{account.get('proxy_scheme') or 'socks5'}://{user + '@' if user else ''}{host}:{port}"


def _mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = None
    return value if isinstance(value, Mapping) else {}


def _names(before: Any, after: Any) -> List[str]:
    before, after = _mapping(before), _mapping(after)
    return sorted(str(key) for key in {*before, *after} if (before.get(key) or None) != (after.get(key) or None))


def changes(before: Mapping[str, Any], after: Mapping[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    found: List[Tuple[str, Dict[str, Any]]] = []

    def compare(kind: str, old: str, new: str) -> None:
        if old != new:
            found.append((kind, {"before": old[:300], "after": new[:300]}))

    def engine(account: Mapping[str, Any]) -> str:
        return _ENGINES.get(str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox"), "")
    compare("name", str(before.get("name") or ""), str(after.get("name") or ""))
    compare("proxy", proxy_of(before), proxy_of(after))
    if proxy_of(before) == proxy_of(after) != "" and (before.get("proxy_password") or "") != (after.get("proxy_password") or ""):
        found.append(("proxy_password", {}))
    compare("tag", str(before.get("stage") or ""), str(after.get("stage") or ""))
    compare("browser", engine(before), engine(after))
    compare("note", str(before.get("_notes") or ""), str(after.get("_notes") or ""))
    settings = sorted({name for key in ("camoufox_settings", "cloakbrowser_settings", "native_settings") for name in _names(before.get(key), after.get(key))})
    if settings:
        found.append(("settings", {"names": settings[:30]}))
    variables = _names(before.get("extra_fields"), after.get("extra_fields"))
    if variables:
        found.append(("variables", {"names": variables[:30]}))
    return found


def record_changes(folder: Path, before: Mapping[str, Any], after: Mapping[str, Any]) -> None:
    for kind, values in changes(before, after):
        write(folder, kind, **values)


def used_by_others(ip: str, histories: Mapping[str, Path], since: int) -> List[Tuple[str, int]]:
    """Profiles that sites saw from this address after `since`, the latest first."""
    found = []
    for name, folder in histories.items():
        row = known_addresses(folder).get(ip)
        if row and row["last"] >= since:
            found.append((name, row["last"]))
    return sorted(found, key=lambda item: -item[1])


def summary(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"openings": sum(event["kind"] == "open" for event in events), "seconds": sum(int(event.get("seconds") or 0) for event in events if event["kind"] == "close")}


def address(exit_seen: str) -> str:
    """"PL · 203.0.113.2" -> "203.0.113.2"."""
    last = str(exit_seen or "").rpartition(" · ")[2]
    return last if "." in last or ":" in last else ""


def addresses(events: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Every address sites have seen, with the first and the last time."""
    found: Dict[str, Dict[str, Any]] = {}
    for event in events:
        ip = address(event.get("exit") or "")
        if ip:
            row = found.setdefault(ip, {"exit": event["exit"], "first": event["time"], "last": event["time"], "times": 0})
            row.update(last=event["time"], times=row["times"] + 1)
    return found


_known: Dict[str, Tuple[Tuple[int, int], Dict[str, Dict[str, Any]]]] = {}


def known_addresses(folder: Path) -> Dict[str, Dict[str, Any]]:
    """The addresses of a profile. Hundreds of files are asked again and again, so only changed ones are read."""
    path = Path(folder) / FILE
    try:
        state = path.stat()
    except OSError:
        return {}
    stamp, known = (state.st_mtime_ns, state.st_size), _known.get(str(path))
    if known is None or known[0] != stamp:
        known = _known[str(path)] = (stamp, addresses(read(folder)))
    return known[1]


def shared(histories: Mapping[str, Path], since: int) -> List[Dict[str, Any]]:
    """Addresses that several profiles have used, those of most profiles first."""
    users: Dict[str, List[Tuple[int, str, str]]] = {}
    for name, folder in histories.items():
        for ip, row in known_addresses(folder).items():
            if row["last"] >= since:
                users.setdefault(ip, []).append((row["last"], name, row["exit"]))
    found = [{"ip": ip, "exit": max(rows)[2], "names": [name for _, name, _ in sorted(rows, reverse=True)]} for ip, rows in users.items() if len(rows) > 1]
    return sorted(found, key=lambda row: (-len(row["names"]), row["ip"]))
