"""One change for many local profiles. Everything is checked before the first profile is touched."""

from __future__ import annotations

import json
from typing import Any, Callable, Dict, List

from app.services import profile_trash
from app.services.proxy_policy import is_proxy_quarantined
from app.storage import db

NO_PROXY = {"proxy_host": "", "proxy_port": None, "proxy_user": "", "proxy_password": "", "proxy_scheme": "socks5", "proxy_pool": ""}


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
        for name in names:
            db.db_update_account(name, {"stage": tag})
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
        done = []
        try:
            for name in names:
                db.db_update_account(name, changes[name])
                done.append(name)
            db.db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
        except BaseException:
            for name in done:
                db.db_update_account(name, {key: accounts[name].get(key, value) for key, value in NO_PROXY.items()})
            db.db_set_setting("proxy_pools", before)
            raise
    return len(names)


def delete(names: List[str]) -> int:
    """Move to the trash. Stops at the first profile that cannot be moved and says how many were."""
    with db._STORAGE_LOCK:
        names, done, problem = _existing(names), [], None
        for name in names:
            try:
                profile_trash.delete(name)
            except (OSError, ValueError) as error:
                problem = error
                break
            done.append(name)
        pools = _pools()
        _release(pools, done)
        db.db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
        if problem:
            raise ValueError(f"{len(done)} of {len(names)} profiles deleted. {problem}") from problem
    return len(done)
