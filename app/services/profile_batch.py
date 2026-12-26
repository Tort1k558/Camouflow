"""Names and proxies for several profiles created at once."""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, Iterable, List

MAX_PROFILES = 500
# What makes a profile somebody: a copy with these would be linked to the first one by any site.
OWN = {"variables", "fingerprint_seed", "user_agent", "platform_version", "brand", "brand_version", "gpu_vendor", "gpu_renderer", "webgl_vendor", "webgl_renderer",
       "hardware_concurrency", "device_memory", "storage_quota", "screen_width", "screen_height", "device_scale_factor", "fonts", "navigator_overrides", "window_overrides",
       "webrtc_ip", "extra_http_headers", "storage_state_path", "cookies_snapshot", "privacy_policy"}


def settings_for_copy(settings: Any) -> Dict[str, Any]:
    """Settings of the browser that a person chose, without the fingerprint and anything of the account."""
    return {key: value for key, value in settings.items() if key not in OWN} if isinstance(settings, dict) else {}


def base_name(name: str) -> str:
    """"Shop 03" -> "Shop", so that the copy continues the numbers."""
    found = re.fullmatch(r"(.*\S)\s+\d{1,9}", name.strip())
    return found[1] if found else name.strip()


def next_names(base: str, count: int, existing: Iterable[str], numbered: bool = False) -> List[str]:
    """"Shop" becomes "Shop 01", "Shop 02"..., continuing after the numbers already used."""
    taken = {name.strip().lower() for name in existing}
    if count == 1 and not numbered and base.lower() not in taken:
        return [base]
    pattern = re.compile(re.escape(base.lower()) + r" (\d{1,9})")
    used = [int(match.group(1)) for match in map(pattern.fullmatch, taken) if match]
    first = max(used, default=0) + 1
    width = max(2, len(str(first + count - 1)))
    return [f"{base} {number:0{width}d}" for number in range(first, first + count)]


def plan(form: Dict[str, Any], existing: Iterable[str], parse_proxy: Callable[[str], Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Accounts to create, or ValueError with the first problem to correct."""
    base = str(form.get("name") or "").strip()
    if not base:
        raise ValueError("Enter a name for the profiles")
    if len(base) > 80:
        raise ValueError("The name is too long")
    source = str(form.get("source") or "none")
    proxies: List[Dict[str, Any]] = []
    if source == "list":
        for number, line in enumerate((line.strip() for line in str(form.get("proxies") or "").splitlines()), start=1):
            if not line:
                continue
            parsed = parse_proxy(line)
            if not parsed:
                raise ValueError(f"Proxy in line {number} is not recognized")
            proxies.append(parsed)
        if not proxies:
            raise ValueError("Paste at least one proxy")
        count = len(proxies)
    else:
        text = str(form.get("count") or "").strip()
        if not text.isdecimal() or int(text) < 1:
            raise ValueError("Enter how many profiles to create")
        count = int(text)
    if count > MAX_PROFILES:
        raise ValueError(f"Create up to {MAX_PROFILES} profiles at a time")
    tag = str(form.get("tag") or "").strip()
    names = next_names(base, count, existing, bool(form.get("like")))
    return [{"name": name, "stage": tag, "_browser_engine": str(form.get("engine") or "camoufox"), **(proxies[index] if proxies else {})}
            for index, name in enumerate(names)]
