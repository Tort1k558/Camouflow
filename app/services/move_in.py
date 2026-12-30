"""Moving from another browser: one file with cookies for every account, the name of the file is the name of the profile."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List

from app.services import adspower_file, dolphin_file, sheet_file

MAX_FILES = 500
MAX_BYTES = 8 * 1024 * 1024
KINDS = {".json", ".txt", ".xlsx"}


MAX_LIST_BYTES = 256 * 1024 * 1024  # one file with all profiles


def safe_name(text: str) -> str:
    """Without what a profile name cannot contain."""
    return re.sub(r"\s+", " ", re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", text)).strip(" .")[:80].strip(" .")


def profile_name(path: Path) -> str:
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", path.stem)
    name = re.sub(r"(?i)[ _.-]*cookies?$|^cookies?[ _.-]+(?=\S)", "", name)
    return re.sub(r"\s+", " ", name).strip(" .")[:80]


def files_of(paths: Iterable[Path]) -> List[Path]:
    """Files themselves and the files directly in chosen folders, in the order a person sees them."""
    found = []
    for path in paths:
        found += [entry for entry in path.iterdir() if entry.is_file()] if path.is_dir() else [path]
    found = [path for path in dict.fromkeys(found) if path.suffix.lower() in KINDS]
    if not found:
        raise ValueError("There are no .json, .txt or .xlsx files here")
    if len(found) > MAX_FILES:
        raise ValueError(f"Choose up to {MAX_FILES} files at a time")
    natural = lambda path: [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", path.stem)]  # noqa: E731
    return sorted(found, key=lambda path: [(isinstance(part, str), part) for part in natural(path)])


def read(paths: Iterable[Path], clean: Callable[[str], List[Dict[str, Any]]], existing: Iterable[str], address: Callable[[str], bool] = bool) -> List[Dict[str, Any]]:
    """What every file will become. A file that cannot be used stays in the list with the reason."""
    known = {name.casefold(): name for name in existing}
    rows, seen = [], set()
    for path in files_of(paths):
        if path.suffix.lower() == ".xlsx":
            try:
                lines = sheet_file.rows(path)
                dolphin = dolphin_file.is_list(lines)
                listed_rows = dolphin_file.rows_of(lines) if dolphin else adspower_file.rows_of(adspower_file.records_of_sheet(lines))
                _read_list(path, listed_rows, clean, known, seen, rows, address, dolphin_file.PROXY if dolphin else _ADSPOWER_PROXY)
            except (OSError, ValueError) as error:  # a workbook about something else may lie in the folder
                rows.append({"file": path.name, "name": path.stem, "cookies": [], "sites": "", "problem": str(error), "exists": False, "proxy": "", "link": ""})
            continue
        try:
            with path.open("r", encoding="utf-8-sig") as stream:
                listed = adspower_file.looks_like(stream.read(20000))
        except (OSError, UnicodeDecodeError):
            listed = False
        if listed:
            if path.stat().st_size > MAX_LIST_BYTES:
                raise ValueError("The file is too large for cookies")
            _read_list(path, adspower_file.rows_of(adspower_file.records(path.read_text(encoding="utf-8-sig"))), clean, known, seen, rows, address)
            continue
        row: Dict[str, Any] = {"file": path.name, "name": profile_name(path) or path.stem, "cookies": [], "sites": "", "problem": "", "exists": False, "proxy": ""}
        rows.append(row)
        try:
            if path.stat().st_size > MAX_BYTES:
                raise ValueError("The file is too large for cookies")
            text = path.read_text(encoding="utf-8-sig")
            if _is_local_storage(path, text):
                raise ValueError("This is local storage. Export the cookies of this profile: sign-ins are usually in them")
            cookies = clean(text)
        except UnicodeDecodeError:
            row["problem"] = "The file is not a text"
            continue
        except (OSError, ValueError) as error:
            row["problem"] = str(error)
            continue
        now = time.time()
        row["cookies"] = [cookie for cookie in cookies if not 0 <= cookie.get("expires", -1) <= now]
        if not row["cookies"]:
            row["problem"] = "All cookies in the file have expired" if cookies else "No cookies found in the text"
            continue
        key = row["name"].casefold()
        if key in seen:
            row["problem"], row["cookies"] = "Another file has the same name", []
            continue
        seen.add(key)
        if key in known:
            row["name"], row["exists"] = known[key], True
        row["sites"] = _sites(row["cookies"])
    return rows


def _is_local_storage(path: Path, text: str) -> bool:
    """Dolphin puts such files into the same folder as cookies."""
    try:
        data = json.loads(text)
    except ValueError:
        return False
    first = data[0] if isinstance(data, list) and data else data
    if not isinstance(first, dict) or "cookies" in first or {"name", "domain"} <= set(first):
        return False
    return "localStorage" in first or all(str(key).startswith(("http://", "https://")) for key in first) and bool(first) or bool(re.search(r"local[ _-]?storage", path.stem, re.IGNORECASE))


def _sites(cookies: List[Dict[str, Any]]) -> str:
    counts: Dict[str, int] = {}
    for cookie in cookies:
        site = cookie["domain"].lstrip(".").removeprefix("www.")
        counts[site] = counts.get(site, 0) + 1
    return ", ".join(sorted(counts, key=lambda site: -counts[site])[:3])


_ADSPOWER_PROXY = "Its proxy cannot be moved. In AdsPower change it to HTTP or SOCKS5 and export again"


def _read_list(path: Path, listed: List[Dict[str, Any]], clean: Callable[[str], List[Dict[str, Any]]], known: Dict[str, str], seen: set, rows: List[Dict[str, Any]], address: Callable[[str], bool], wrong_proxy: str = _ADSPOWER_PROXY) -> None:
    """One file with many profiles. A profile without cookies is moved as well: it has a name and a proxy."""
    now = time.time()
    for found in listed:
        title = safe_name(found["title"]) or "AdsPower"
        name, number = title, 2
        while name.casefold() in seen:  # names repeat there
            name, number = f"{title[:74]} {number}", number + 1
        seen.add(name.casefold())
        row: Dict[str, Any] = {"file": path.name, "name": name, "cookies": [], "sites": "", "problem": found["problem"], "exists": False, "proxy": found["proxy"], "link": found["link"] if found["proxy"] else "", "tag": found["tag"], "note": found["note"]}
        rows.append(row)
        if row["problem"]:
            continue
        if row["proxy"] and not address(row["proxy"]):
            row["problem"] = wrong_proxy
            continue
        try:
            cookies = clean(found["cookies"]) if found["cookies"] else []
        except ValueError as error:
            row["problem"] = str(error)
            continue
        row["cookies"] = [cookie for cookie in cookies if not 0 <= cookie.get("expires", -1) <= now]
        row["sites"] = _sites(row["cookies"])
        if name.casefold() in known:
            row["name"], row["exists"] = known[name.casefold()], True


def with_proxies(rows: List[Dict[str, Any]], text: str, parse: Callable[[str], Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Proxies by profile name. What the person writes comes first, then the proxy from the file."""
    own = {row["name"]: parse(row["proxy"]) for row in rows if not row["problem"] and row.get("proxy")}
    return {**own, **_written(rows, text, parse)}


def _written(rows: List[Dict[str, Any]], text: str, parse: Callable[[str], Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """A line is a proxy, in the order of the list, or a name and its proxy."""
    names = [row["name"] for row in rows if not row["problem"]]
    known = {name.casefold(): name for name in names}
    lines = [(number, line.strip()) for number, line in enumerate(text.splitlines(), start=1) if line.strip()]
    named, plain = {}, []
    for number, line in lines:
        # The name first: "Shop 1;203.0.113.1:1080" could also be read as an address with a strange host.
        name, value = next(((name, value) for mark in ("\t", ";", ",") for name, _, value in [line.partition(mark)] if value and name.strip().casefold() in known), ("", line))
        proxy = parse(value.strip())
        if not proxy or (not name and re.search(r"[\s;,]", line)):
            raise ValueError(f"Line {number} has no proxy or an unknown profile name")
        if not name:
            plain.append(proxy)
            continue
        if known[name.strip().casefold()] in named:
            raise ValueError(f"Line {number} gives a second proxy to the same profile")
        named[known[name.strip().casefold()]] = proxy
    if named and plain:
        raise ValueError("Either name a profile in every line or in none")
    if plain and len(plain) != len(names):
        raise ValueError(f"{len(plain)} proxies for {len(names)} profiles. Give one to each, or write the name first: name;proxy")
    return named or dict(zip(names, plain))


def to_team(client: Any, rows: List[Dict[str, Any]], addresses: Dict[str, str], engine: str, leave: Callable[[Dict[str, Any], List[Dict[str, Any]]], None]) -> int:
    """Create the profiles in the team. After a failure the same files can be moved again: existing profiles only get their cookies."""
    present = {str(row.get("name") or "").casefold(): row for row in client.profiles()}
    proxies = {str(row.get("value") or ""): str(row.get("id") or "") for row in client.proxies()} if addresses else {}
    for number, row in enumerate(rows):
        try:
            address, proxy = addresses.get(row["name"], ""), ""
            if address:
                proxy = proxies.get(address) or str(client.create_proxy({"value": address, "group_name": "Default"}).get("id") or "")
                proxies[address] = proxy
            profile = present.get(row["name"].casefold())
            if profile is None:
                profile = client.create_profile({"name": row["name"], "group_name": row.get("tag") or "Default", "browser_engine": engine, **({"proxy_id": proxy} if proxy else {})})
                if row.get("note"):
                    client.update_profile(str(profile["id"]), {"note": row["note"]})
                present[row["name"].casefold()] = profile
            elif proxy:
                client.update_profile(str(profile["id"]), {"proxy_id": proxy})
            if proxy:
                client.update_proxy(proxy, {"assigned_profile_id": str(profile["id"])})
            if row["cookies"]:
                leave(profile, row["cookies"])
        except Exception as error:
            raise ValueError(f"Moved {number} of {len(rows)} profiles, then stopped. Move the same files again to go on. {error}") from error
    return len(rows)
