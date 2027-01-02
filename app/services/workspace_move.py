"""Scenarios, the list of proxies, links to change IP, shared variables and tags for another computer.

Only additions: what the new computer already has stays as it is. Approvals of Python steps are not carried,
so that code from a file is looked at by a person before it runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping

from app.services.python_script import from_outside, without_mark
from app.services import ip_change
from app.storage import db

FILE = "camouflow-workspace.json"
MAX_BYTES = 64 * 1024 * 1024
KEYS = ("scenarios", "proxies", "variables")


def _setting(key: str, kind: type) -> Any:
    try:
        value = json.loads(db.db_get_setting(key) or "null")
    except ValueError:
        value = None
    return value if isinstance(value, kind) else kind()


def _entries(pool: Any) -> List[Dict[str, Any]]:
    rows = pool.get("proxies") if isinstance(pool, dict) else None
    return [row for row in rows if isinstance(row, dict) and row.get("value")] if isinstance(rows, list) else []


def save(folder: Path) -> None:
    pools = {str(name): [{key: str(row.get(key) or "") for key in ("value", "name", "assigned_to")} for row in _entries(pool)]
             for name, pool in _setting("proxy_pools", dict).items()}
    data = {"schema": 1, "scenarios": [{"name": s.name, "steps": s.steps, "description": s.description} for s in db.db_get_scenarios()],
            "proxies": pools, "links": _setting(ip_change.SETTING, dict), "variables": _setting("shared_variables", dict), "tags": _setting("stages_json", list)}
    part = folder / (FILE + ".part")
    try:  # a full stick must not spoil the earlier copy
        part.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        part.replace(folder / FILE)
    finally:
        part.unlink(missing_ok=True)


def _read(folder: Path) -> Dict[str, Any]:
    path = folder / FILE
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError
        data = json.loads(path.read_text(encoding="utf-8"))
        kinds = {"scenarios": list, "proxies": dict, "links": dict, "variables": dict, "tags": list}
        if data["schema"] != 1 or any(not isinstance(data[key], kind) for key, kind in kinds.items()):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError(f"The file {FILE} cannot be read") from None
    return data


def _scenarios(rows: List[Any]) -> int:
    have = {s.name: without_mark(s.steps) for s in db.db_get_scenarios()}
    rows = [row for row in rows if isinstance(row, dict) and isinstance(row.get("steps"), list) and str(row.get("name") or "").strip()]
    names: Dict[str, str] = {}
    for row in rows:
        original = name = str(row["name"])
        number = 2
        while name in have and have[name] != without_mark(row["steps"]) or name not in have and db._scenario_path(name).exists():
            name, number = f"{original} ({number})", number + 1
        names[original] = name
    added = 0
    for row in rows:
        name = names[str(row["name"])]
        if name in have:
            continue  # the same scenario is already here
        for step in row["steps"]:
            if isinstance(step, dict) and step.get("action") == "run_scenario":
                for key in ("scenario", "scenario_name", "name", "value"):
                    if step.get(key) in names:
                        step[key] = names[step[key]]
        db.db_save_scenario(name, from_outside(row["steps"]), row.get("description"))
        have[name] = without_mark(row["steps"])
        added += 1
    return added


def restore(folder: Path, profiles: Mapping[str, str]) -> Dict[str, int]:
    """`profiles`: name in the archive -> name here, for proxies that belong to a profile. Tells how much was added."""
    data = _read(folder)
    added = dict.fromkeys(KEYS, 0)
    added["scenarios"] = _scenarios(data["scenarios"])
    with db._STORAGE_LOCK:
        pools = _setting("proxy_pools", dict)
        have = {ip_change.key(row["value"]) for pool in pools.values() for row in _entries(pool)}
        for name, rows in data["proxies"].items():
            for row in _entries({"proxies": rows}):
                key = ip_change.key(row["value"])
                if not key or key in have:
                    continue
                pool = pools.setdefault(str(name), {"proxies": []})
                pool.setdefault("proxies", []).append({"value": str(row["value"]), "name": str(row.get("name") or ""),
                                                       "assigned_to": profiles.get(str(row.get("assigned_to") or ""), "")})
                have.add(key)
                added["proxies"] += 1
        links = {str(key): link for key, link in data["links"].items() if isinstance(link, str) and ip_change.is_link(link)}
        old = _setting("shared_variables", dict)
        fresh = {str(key): value for key, value in data["variables"].items() if key not in old}
        added["variables"] = len(fresh)
        tags = _setting("stages_json", list)
        db.db_set_settings({"proxy_pools": json.dumps(pools, ensure_ascii=False), ip_change.SETTING: json.dumps({**links, **_setting(ip_change.SETTING, dict)}),
                            "shared_variables": json.dumps({**fresh, **old}, ensure_ascii=False),
                            "stages_json": json.dumps(tags + [tag for tag in data["tags"] if tag not in tags], ensure_ascii=False)})
    return added
