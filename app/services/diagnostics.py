"""Support bundle: versions, counts and redacted logs. No profiles, cookies, settings or scenario contents."""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
import zipfile
from importlib import metadata
from pathlib import Path
from typing import Any

MAX_LOG_LINES = 2000
PACKAGES = ("camoufox", "cloakbrowser", "playwright", "PyQt6", "browserforge", "httpx")
README = """CamouFlow diagnostics

Included: application and package versions, operating system, counts of profiles,
scenarios and proxies, names of installed browser builds, recent application log
lines and the end of logs/proxy.log.

Not included: browser profiles, cookies, sessions, scenario steps, profile or shared
variables, settings.json, accounts.json, API keys and account tokens.

Log lines are redacted automatically: credentials in URLs and proxy lines, e-mail
addresses, IP addresses, bearer tokens, API keys and your user folder name. Automatic
redaction can miss unusual formats, so read app.log and proxy.log before sharing.
"""

_REDACTIONS = (
    (re.compile(r"(?<!\d)\d{6,12}:[A-Za-z0-9_-]{30,64}"), "<bot key>"),
    # scheme://user:password@host
    (re.compile(r"(\b[a-z][a-z0-9+.\-]*://)[^\s/@:]+(?::[^\s/@]*)?@", re.I), r"\1<credentials>@"),
    # host:port:user:password and user:password@host:port proxy lines
    (re.compile(r"\b([\w.\-]+:\d{2,5}):[^\s:@]+:[^\s:@]+"), r"\1:<credentials>"),
    (re.compile(r"(?<![\w/])[^\s:@/]+:[^\s:@/]+@([\w.\-]+:\d{2,5})\b"), r"<credentials>@\1"),
    (re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/\-]+=*", re.I), r"\1 <token>"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]+"), "<token>"),
    (re.compile(r"\b(?:sk|pk|rk|ghp|gho|xox[abp])[-_][A-Za-z0-9_\-]{12,}"), "<key>"),
    (re.compile(r"((?:api[_-]?key|token|password|passwd|secret|totp|cookie)\"?\s*[=:]\s*\"?)[^\s\"',;&]+", re.I), r"\1<redacted>"),
    (re.compile(r"\b[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+\b"), "<email>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
)


def redact_secrets(text: str) -> str:
    """Remove passwords, tokens and keys, but keep names and addresses the user recognizes."""
    for pattern, replacement in _REDACTIONS[:-2]:
        text = pattern.sub(replacement, text)
    return text


def redact(text: str) -> str:
    """Remove credentials and personal identifiers from one block of log text."""
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    home = str(Path.home())
    if len(home) > 3:
        text = re.sub(re.escape(home), "<home>", text, flags=re.I)
        text = re.sub(re.escape(home.replace("\\", "/")), "<home>", text, flags=re.I)
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    if len(user) > 2:
        text = re.sub(r"(?<![\w])" + re.escape(user) + r"(?![\w])", "<user>", text, flags=re.I)
    return text


def _tail(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-MAX_LOG_LINES:])


def _package_versions() -> dict[str, str]:
    result = {}
    for name in PACKAGES:
        try:
            result[name] = metadata.version(name)
        except Exception:
            result[name] = "not installed"
    return result


def _camoufox_builds() -> dict[str, Any]:
    try:
        from camoufox import multiversion

        builds = [{"build": item.version.full_string, "active": bool(item.is_active)}
                  for item in multiversion.list_installed()]
        return {"installed": builds}
    except Exception as exc:
        return {"error": type(exc).__name__}


def build_report() -> dict[str, Any]:
    """Collect non-identifying facts about the installation and workspace."""
    from app.storage import db
    from app.version import APP_VERSION

    def count(reader) -> int | str:
        try:
            return len(reader())
        except Exception as exc:
            return f"error: {type(exc).__name__}"

    accounts = []
    try:
        accounts = db.db_get_accounts()
    except Exception:
        pass
    engines: dict[str, int] = {}
    with_proxy = 0
    for account in accounts:
        engine = str(account.get("_browser_engine") or account.get("browser_engine") or db.DEFAULT_BROWSER_ENGINE)
        engines[engine] = engines.get(engine, 0) + 1
        with_proxy += bool(account.get("proxy_host") or account.get("proxy_pool"))
    ai_key = ""
    try:
        ai_key = db.db_get_setting("ai_api_key") or ""
    except Exception:
        pass
    return {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "app_version": APP_VERSION,
        "packaged": bool(getattr(sys, "frozen", False)),
        "python": platform.python_version(),
        "system": f"{platform.system()} {platform.release()} ({platform.version()})",
        "machine": platform.machine(),
        "packages": _package_versions(),
        "camoufox": _camoufox_builds(),
        "workspace": {
            "profiles": len(accounts) if accounts else count(db.db_get_accounts),
            "profiles_by_engine": engines,
            "profiles_with_proxy": with_proxy,
            "scenarios": count(db.db_get_scenarios),
            "ai_enabled": str(db.db_get_setting("ai_enabled") or "").strip().lower() in {"1", "true", "yes", "on"},
            "ai_key_set": bool(ai_key.strip()),
        },
    }


def export_diagnostics(target: Path, app_log: str = "") -> Path:
    """Write the support archive and return its path."""
    from app.storage import db

    target = Path(target)
    if target.suffix.lower() != ".zip":
        target = target.with_name(target.name + ".zip")
    target.parent.mkdir(parents=True, exist_ok=True)
    report = json.dumps(build_report(), ensure_ascii=False, indent=2)
    lines = str(app_log or "").splitlines()[-MAX_LOG_LINES:]
    temporary = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("README.txt", README)
            archive.writestr("report.json", redact(report))
            archive.writestr("app.log", redact("\n".join(lines)))
            archive.writestr("proxy.log", redact(_tail(db.DATA_ROOT / "logs" / "proxy.log")))
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target
