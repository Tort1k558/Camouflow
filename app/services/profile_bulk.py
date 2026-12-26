"""One change for many local profiles. Everything is checked before the first profile is touched."""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Dict, List

from app.services import profile_trash
from app.services.proxy_policy import is_proxy_quarantined
from app.storage import db

NO_PROXY = {"proxy_host": "", "proxy_port": None, "proxy_user": "", "proxy_password": "", "proxy_scheme": "socks5", "proxy_pool": ""}


def in_team(client: Any, names: List[str], action: str, value: str = "") -> str:
    """The same changes for team profiles. The server takes up to 500 at a time."""
    known = {str(row.get("name") or ""): str(row.get("id") or "") for row in client.profiles()}
    if not names or any(name not in known for name in names):
        raise ValueError("The list of profiles has changed. Select them again")
    ids, left = [known[name] for name in names], 0
    if action == "tag" and len(value.strip()) > 80:
        raise ValueError("The tag is too long")
    for first in range(0, len(ids), 500):
        part = ids[first:first + 500]
        if action == "delete":
            client.delete_profiles(part)
        else:
            changes = {"group_name": value.strip() or "Default"} if action == "tag" else {"proxies": "free" if value else "none"}
            left += int(client.change_profiles(part, changes).get("left") or 0)
    if action == "delete":
        return f"{len(ids)} profiles deleted from the team"
    if action == "tag":
        return f"Tag changed for {len(ids)} profiles"
    if not value:
        return f"Proxy removed from {len(ids)} profiles"
    return f"The team has no free proxies left: {left} profiles are still without one" if left else "Every selected profile has a proxy"


def _existing(names: List[str]) -> List[str]:
    known = {str(row.get("name") or "") for row in db.db_get_accounts()}
    wanted = list(dict.fromkeys(str(name) for name in names))
    if not wanted or any(name not in known for name in wanted):
        raise ValueError("The list of profiles has changed. Select them again")
    return wanted


def _pools() -> Dict[str, Any]:
    pools = json.loads(db.db_get_setting("proxy_pools") or "{}")
    return pools if isinstance(pools, dict) else {}


def _entries(pools: Dict[str, Any], pool: str) -> List[Dict[str, Any]]:
    details = pools.get(pool)
    return [entry for entry in (details.get("proxies") or []) if isinstance(entry, dict)] if isinstance(details, dict) else []


def _release(pools: Dict[str, Any], names: List[str]) -> None:
    for pool in pools:
        for entry in _entries(pools, pool):
            if entry.get("assigned_to") in names:
                entry["assigned_to"] = ""


def _free(pools: Dict[str, Any], pool: str, parse: Callable[[str], Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [entry for entry in _entries(pools, pool)
            if not str(entry.get("assigned_to") or "").strip() and not is_proxy_quarantined(entry) and parse(str(entry.get("value") or ""))]


def groups(parse: Callable[[str], Dict[str, Any]]) -> List[Dict[str, Any]]:
    pools = _pools()
    return [{"name": pool, "free": len(_free(pools, pool, parse))} for pool in sorted(pools)]


def set_tag(names: List[str], tag: str) -> int:
    tag = str(tag or "").strip()
    if len(tag) > 80:
        raise ValueError("The tag is too long")
    with db._STORAGE_LOCK:
        names = _existing(names)
        db.db_change_accounts({name: {"stage": tag} for name in names})
    return len(names)


def set_proxies(names: List[str], pool: str, parse: Callable[[str], Dict[str, Any]]) -> int:
    """Give every profile its own free proxy from the group, or remove proxies when no group is named."""
    with db._STORAGE_LOCK:
        names = _existing(names)
        before = db.db_get_setting("proxy_pools") or "{}"
        accounts = {row["name"]: dict(row) for row in db.db_get_accounts()}
        pools = _pools()
        _release(pools, names)
        changes = {name: dict(NO_PROXY) for name in names}
        if pool:
            free = _free(pools, pool, parse)
            if len(free) < len(names):
                raise ValueError(f"{pool} has {len(free)} free proxies for {len(names)} profiles. Add proxies or select fewer profiles")
            for name, entry in zip(names, free):
                entry["assigned_to"] = name
                changes[name].update(parse(str(entry["value"])), proxy_pool=pool)
        db.db_change_accounts(changes)
        try:
            db.db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
        except BaseException:
            db.db_change_accounts({name: {key: accounts[name].get(key, value) for key, value in NO_PROXY.items()} for name in names})
            db.db_set_setting("proxy_pools", before)
            raise
    return len(names)


def delete(names: List[str]) -> int:
    """Move to the trash. Stops at the first profile that cannot be moved and says how many were.

    Every profile is moved safely on its own. The storage is free between them, because the window
    waits for it: three hundred profiles under one lock stopped the window for six seconds.
    """
    names, done, problem = _existing(names), [], None
    for name in names:
        try:
            profile_trash.delete(name)
        except (OSError, ValueError) as error:
            problem = error
            break
        done.append(name)
        time.sleep(0.001)
    with db._STORAGE_LOCK:
        pools = _pools()
        _release(pools, done)
        db.db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
    if problem:
        raise ValueError(f"{len(done)} of {len(names)} profiles deleted. {problem}") from problem
    return len(done)
