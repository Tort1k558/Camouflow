"""One change for many local profiles. Everything is checked before the first profile is touched."""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Collection, Dict, List, Optional, Set, Tuple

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


def identity(fields: Dict[str, Any]) -> Optional[Tuple[str, ...]]:
    """One proxy written as address:port:login:password and as a link is still one address for sites."""
    host = str(fields.get("proxy_host") or "").strip().lower()
    return (host, *(str(fields.get(key) or "") for key in ("proxy_port", "proxy_user", "proxy_password"))) if host else None


def used_proxies(besides: Collection[str] = ()) -> Set[Tuple[str, ...]]:
    """What profiles have now, from groups or written by hand."""
    return {found for row in db.db_get_accounts() if row.get("name") not in besides and (found := identity(row))}


def _free(pools: Dict[str, Any], pool: str, parse: Callable[[str], Dict[str, Any]], used: Collection[Tuple[str, ...]]) -> List[Dict[str, Any]]:
    """Every address once, and none that another profile has."""
    free = [entry for entry in _entries(pools, pool) if not str(entry.get("assigned_to") or "").strip() and not is_proxy_quarantined(entry)]
    found, seen = [], set(used)
    for entry in sorted(free, key=lambda entry: (entry.get("last_check") or {}).get("status") == "fail"):  # one that did not work comes last
        address = identity(parse(str(entry.get("value") or "")))
        if address and address not in seen:
            seen.add(address)
            found.append(entry)
    return found


def working(pool: str, parse: Callable[[str], Dict[str, Any]]) -> int:
    """Free ones of the group that have not failed their last check."""
    return sum((entry.get("last_check") or {}).get("status") != "fail" for entry in _free(_pools(), pool, parse, used_proxies()))


def follow_correction(owner: str, old: str, new: str, parse: Callable[[str], Dict[str, Any]]) -> bool:
    """The proxy that a group has given to a profile was corrected, for example its password: the profile goes through it, too.

    A profile that has got another proxy since then keeps that one.
    """
    fields = parse(new)
    with db._STORAGE_LOCK:
        row = next((row for row in db.db_get_accounts() if str(row.get("name") or "") == owner), None)
        if not row or not fields or identity(row) is None or identity(row) != identity(parse(old)):
            return False
        db.db_update_account(owner, {key: fields.get(key, NO_PROXY[key]) for key in NO_PROXY if key != "proxy_pool"})
    return True


def rename_group(old: str, new: str) -> None:
    changes = {str(row["name"]): {"proxy_pool": new} for row in db.db_get_accounts() if str(row.get("proxy_pool") or "") == old}
    if changes:
        db.db_change_accounts(changes)


def take_back(name: str, parse: Callable[[str], Dict[str, Any]]) -> str:
    """After a profile returns from the trash: its proxy is its own again, or the name of the profile that has got it meanwhile.

    The proxy is never removed here: without one the profile would show the address of this computer.
    """
    with db._STORAGE_LOCK:
        rows = {str(row.get("name") or ""): row for row in db.db_get_accounts()}
        address = identity(rows.get(name) or {})
        if address is None:
            return ""
        other = next((owner for owner, row in rows.items() if owner != name and identity(row) == address), "")
        if other:
            return other
        pools = _pools()
        for pool in pools:
            for entry in _entries(pools, pool):
                if not str(entry.get("assigned_to") or "").strip() and identity(parse(str(entry.get("value") or ""))) == address:
                    entry["assigned_to"] = name
                    db.db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
                    db.db_update_account(name, {"proxy_pool": pool})
                    return ""
    return ""


def values_of(name: str, pool: str) -> List[str]:
    return [str(entry.get("value") or "") for entry in _entries(_pools(), pool) if entry.get("assigned_to") == name]


def groups(parse: Callable[[str], Dict[str, Any]]) -> List[Dict[str, Any]]:
    pools, used = _pools(), used_proxies()
    return [{"name": pool, "free": len(_free(pools, pool, parse, used))} for pool in sorted(pools)]


def set_tag(names: List[str], tag: str) -> int:
    tag = str(tag or "").strip()
    if len(tag) > 80:
        raise ValueError("The tag is too long")
    with db._STORAGE_LOCK:
        names = _existing(names)
        db.db_change_accounts({name: {"stage": tag} for name in names})
    return len(names)


def set_proxy(name: str, fields: Dict[str, Any]) -> None:
    """This very proxy for one profile; what it had from a group is free again."""
    with db._STORAGE_LOCK:
        _existing([name])
        pools = _pools()
        _release(pools, [name])
        db.db_change_accounts({name: {**NO_PROXY, **fields}})
        db.db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))


def set_proxies(names: List[str], pool: str, parse: Callable[[str], Dict[str, Any]], another: bool = False) -> int:
    """Give every profile its own free proxy from the group, or remove proxies when no group is named.

    A profile that already has a working one from this group keeps it: a new address without a reason looks suspicious
    to sites. `another`: a different one is asked for.
    """
    with db._STORAGE_LOCK:
        names = _existing(names)
        before = db.db_get_setting("proxy_pools") or "{}"
        accounts = {row["name"]: dict(row) for row in db.db_get_accounts()}
        pools = _pools()
        had = {str(entry.get("value") or "") for group in pools for entry in _entries(pools, group) if entry.get("assigned_to") in names}
        kept = {} if another else {str(entry["assigned_to"]): entry for entry in _entries(pools, pool) if entry.get("assigned_to") in names and not is_proxy_quarantined(entry)
                                   and (entry.get("last_check") or {}).get("status") != "fail" and parse(str(entry.get("value") or ""))}
        _release(pools, names)
        changes = {name: dict(NO_PROXY) for name in names}
        if pool:
            # Another proxy is asked for: the one that has just been given back comes last.
            free = sorted(_free(pools, pool, parse, used_proxies(names)), key=lambda entry: str(entry.get("value") or "") in had)
            own = {identity(parse(str(entry["value"]))) for entry in kept.values()}
            others = [entry for entry in free if identity(parse(str(entry["value"]))) not in own]
            chosen = {**kept, **dict(zip([name for name in names if name not in kept], others))}
            if len(chosen) < len(names):
                raise ValueError(f"{pool} has {len(free)} free proxies for {len(names)} profiles. Add proxies or select fewer profiles")
            for name, entry in chosen.items():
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
