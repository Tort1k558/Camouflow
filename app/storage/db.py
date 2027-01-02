from functools import wraps
from threading import RLock

import copy
import hashlib
import json
import unicodedata
import logging
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.storage import profile_history

LOGGER = logging.getLogger(__name__)
_STORAGE_LOCK = RLock()


def _serialized_write(func):
    @wraps(func)
    def locked(*args, **kwargs):
        with _STORAGE_LOCK:
            return func(*args, **kwargs)
    return locked


APP_NAME = "CamouFlow"
CODE_ROOT = Path(__file__).resolve().parents[2]


def _portable_root() -> Path:
    """
    Portable root is the directory next to the executable (frozen) or repo root (source).
    """
    if getattr(sys, "frozen", False):
        try:
            return Path(sys.executable).resolve().parent
        except Exception:
            return Path.cwd().resolve()
    return CODE_ROOT


def _is_portable_mode() -> bool:
    env = str(os.getenv("CAMOUFLOW_PORTABLE") or "").strip().lower()
    if env in {"1", "true", "yes", "y", "on"}:
        return True

    # "portable.flag" is a common pattern for zip/usb-style distributions.
    try:
        return (_portable_root() / "portable.flag").exists()
    except Exception:
        return False


def _data_root() -> Path:
    """
    Store data next to the executable / project directory by default.

    Override with CAMOUFLOW_DATA_DIR.
    """
    override = str(os.getenv("CAMOUFLOW_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()

    if getattr(sys, "frozen", False) and not _is_portable_mode():
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / APP_NAME
        if sys.platform.startswith("linux"):
            base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share").expanduser()
            if not base.is_absolute():
                raise ValueError("XDG_DATA_HOME must be an absolute path")
            return base / APP_NAME

    # Preserve Windows and source-run portable storage.
    return _portable_root()


DATA_ROOT = _data_root()
OUTPUTS_DIR = DATA_ROOT / "outputs"
SETTINGS_DIR = DATA_ROOT / "settings"
ACCOUNTS_FILE = SETTINGS_DIR / "accounts.json"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"
PROFILES_DIR = DATA_ROOT / "profiles"
SCENARIOS_DIR = DATA_ROOT / "scenaries"

# Backward-compatible export (older code imports PROJECT_ROOT)
PROJECT_ROOT = DATA_ROOT

CAMOUFOX_DEFAULTS: Dict[str, Any] = {
    "headless": False,
    "humanize": True,
    "locale": "",
    "timezone": "",
    "os": [],
    "fonts": [],
    "window_width": 0,
    "window_height": 0,
    "screen_width": 0,
    "screen_height": 0,
    "webgl_vendor": "",
    "webgl_renderer": "",
    "persistent_context": True,
    "enable_cache": True,
    "block_webrtc": False,
    "block_images": False,
    "block_webgl": False,
    "disable_coop": False,
    "addons": [],
    "exclude_addons": [],
    "navigator_overrides": {},
    "window_overrides": {},
    "permissions": [],
    "extra_http_headers": {},
    "storage_state_path": "",
    "ignore_https_errors": False,
    "java_script_enabled": True,
    "bypass_csp": False,
    "accept_downloads": True,
}

CLOAKBROWSER_DEFAULTS: Dict[str, Any] = {
    "headless": False,
    "stealth_args": True,
    "backend": "",
    "humanize": True,
    "human_preset": "default",
    "human_mouse_speed": 0,
    "human_typing_delay_min": 0,
    "human_typing_delay_max": 0,
    "human_scroll_intensity": 0,
    "human_actionability_wait": True,
    "locale": "",
    "timezone": "",
    "platform": "windows",
    "platform_version": "",
    "brand": "",
    "brand_version": "",
    "user_agent": "",
    "window_width": 0,
    "window_height": 0,
    "screen_width": 0,
    "screen_height": 0,
    "gpu_vendor": "",
    "gpu_renderer": "",
    "hardware_concurrency": 0,
    "device_memory": 0,
    "storage_quota": 0,
    "fingerprint_seed": 0,
    "fingerprint_noise": True,
    "webrtc_ip": "",
    "geoip": False,
    "proxy_bypass": "",
    "disable_http2": False,
    "color_scheme": "",
    "launch_args": [],
    "persistent_context": True,
    "extension_paths": [],
    "permissions": [],
    "extra_http_headers": {},
    "storage_state_path": "",
    "ignore_https_errors": False,
    "java_script_enabled": True,
    "bypass_csp": False,
    "accept_downloads": True,
}

NATIVE_DEFAULTS: Dict[str, Any] = {
    "color_scheme": "",
    "reduced_motion": "",
    "forced_colors": "",
    "contrast": "",
    "privacy_policy": {},
    "binary_source": "explicit",
    "binary_store": "",
    "executable_path": "",
    "environment": "desktop",
    "window_width": 1366,
    "window_height": 768,
    "device_scale_factor": 1.0,
    "locale": "en-US",
    "timezone": "UTC",
    "permissions": [],
    "headless": False,
    "persistent_context": True,
    "humanize": False,
    "storage_state_path": "",
    "extra_http_headers": {},
}

BROWSER_ENGINES = {"camoufox", "cloakbrowser", "native"}
DEFAULT_BROWSER_ENGINE = "camoufox"


def get_defined_stages() -> List[str]:
    """
    Return user-defined stages from settings; no built-in defaults.
    """
    try:
        settings = _load_settings()
        raw = settings.get("stages_json") if isinstance(settings, dict) else None
        if isinstance(raw, str):
            import json

            return list(json.loads(raw))
        if isinstance(raw, list):
            return [str(v) for v in raw]
    except Exception:
        LOGGER.exception("Failed to load stages from settings")
        return []
    return []


@dataclass
class Scenario:
    name: str
    steps: List[Dict]
    description: Optional[str] = None


# Folders that could not be moved to their new names yet, by the lower-case profile name.
_OLD_FOLDERS: Dict[str, str] = {}


def _old_profile_folder(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", name or "profile")


def _full_profile_folder(name: str) -> str:
    """Letters outside English become "_", so such names also get a mark: without it all names of the same length would share one folder."""
    folder = _old_profile_folder(name)
    if (name or "").isascii():
        return folder
    return f"{folder[:60]}-{_name_mark(name)}"


def _name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name or "").casefold()


def _name_mark(name: str) -> str:
    return hashlib.sha256(_name_key(name).encode("utf-8")).hexdigest()[:10]


def _short_profile_folder(name: str) -> str:
    """Windows gives a path 260 characters and Chromium goes about 130 deeper: in a long folder sites cannot keep their data."""
    folder = _full_profile_folder(name)
    return folder if len(folder) <= 40 else f"{_old_profile_folder(name)[:24]}-{_name_mark(name)}"


def _safe_profile_name(email: str) -> str:
    """Folder name of a profile."""
    waiting = _OLD_FOLDERS.get(_name_key(email))
    return waiting if waiting and (PROFILES_DIR / waiting).is_dir() else _short_profile_folder(email)


def _move_old_profile_folders() -> None:
    """Once, for profiles whose folders were named by the earlier rules. A folder in use is moved at a later start."""
    for account in _load_accounts_raw(strict=False):
        name = str(account.get("name") or "").strip()
        if not name:
            continue
        _OLD_FOLDERS.pop(_name_key(name), None)
        short = _short_profile_folder(name)
        earlier = [folder for folder in dict.fromkeys((_full_profile_folder(name), _old_profile_folder(name))) if folder != short]
        if not earlier or (PROFILES_DIR / short).exists():
            continue
        for folder in earlier:
            old = PROFILES_DIR / folder
            if not old.is_dir() or old.is_symlink() or old.is_junction():
                continue
            try:
                old.rename(PROFILES_DIR / short)
            except OSError:
                _OLD_FOLDERS[_name_key(name)] = old.name
                LOGGER.warning("A profile folder is in use and keeps its old name for now")
            break


def _move_long_team_folders() -> None:
    """The same for profiles of a team, whose folders had names of 64 characters."""
    place = PROFILES_DIR / ".cloud"
    if not place.is_dir() or place.is_symlink() or place.is_junction():
        return
    for old in list(place.iterdir()):
        if not re.fullmatch(r"[0-9a-f]{64}", old.name) or not old.is_dir() or old.is_symlink() or old.is_junction():
            continue
        if not (place / old.name[:32]).exists():
            try:
                old.rename(place / old.name[:32])
            except OSError:
                LOGGER.warning("The folder of a team profile is in use and keeps its old name for now")


def profile_dir_for_email(email: str) -> Path:
    return PROFILES_DIR / _safe_profile_name(email)


def _unsafe_windows_name(name: str) -> bool:
    stem = name.split(".", 1)[0].upper()
    return (name.endswith((".", " ")) or stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
            or stem in {f"{prefix}{n}" for prefix in ("COM", "LPT") for n in range(1, 10)}
            or any(ord(c) < 32 or c in '<>"|?*' for c in name))


def checked_profile_dir_for_email(name: str, *, renamed_from: Optional[str] = None, accounts: Optional[List[Dict]] = None) -> Path:
    """Validate dedicated browser storage before creating, moving or removing it."""
    storage_name = _safe_profile_name(name)
    if _unsafe_windows_name(storage_name) or storage_name.casefold() == ".cloud":
        raise ValueError("Enter a profile name with a valid browser directory")
    path = profile_dir_for_email(name)
    if path.is_symlink() or path.is_junction():
        raise ValueError("Profile directory must not be a filesystem link")
    root, target = PROFILES_DIR.resolve(), path.resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError("Profile directory must remain inside the profiles workspace")
    allowed_names = {name.casefold()}
    if renamed_from is not None:
        allowed_names.add(renamed_from.casefold())
    matches = 0
    for account in _load_accounts_raw(strict=True) if accounts is None else accounts:
        other = str(account.get("name") or "").strip()
        if other and _safe_profile_name(other).casefold() == storage_name.casefold():
            matches += 1
            if other.casefold() not in allowed_names or matches > 1:
                raise ValueError("Profile name shares another profile's browser directory; choose a distinct name")
    return path


def cloud_profile_scope(server_url: str, team_id: str, profile_id: str) -> Dict[str, str]:
    from urllib.parse import urlsplit
    from uuid import UUID

    parsed = urlsplit(str(server_url).strip())
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.path not in {"", "/"}
            or parsed.query or parsed.fragment):
        raise ValueError("Cloud storage requires a valid server origin")
    host = parsed.hostname.lower().encode("idna").decode("ascii")
    if ":" in host:
        host = f"[{host}]"
    port = parsed.port
    if port == 0:
        raise ValueError("Cloud storage requires a valid server port")
    default_port = 443 if parsed.scheme == "https" else 80
    origin = f"{parsed.scheme}://{host}" + (f":{port}" if port and port != default_port else "")
    return {"server_url": origin, "team_id": str(UUID(str(team_id))), "profile_id": str(UUID(str(profile_id)))}


def profile_storage_to_read(name: str, scope: Optional[Dict[str, str]] = None) -> Path:
    """Where the files of a profile are, for reading only.

    Hundreds of profiles are looked through before one opens. The checked functions compare every name with
    every other: with a thousand profiles that took three seconds.
    """
    if scope is None:
        return profile_dir_for_email(name)
    import hashlib

    identity = cloud_profile_scope(scope["server_url"], scope["team_id"], scope["profile_id"])
    mark = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    short, long = PROFILES_DIR / ".cloud" / mark[:32], PROFILES_DIR / ".cloud" / mark
    return long if long.is_dir() and not short.exists() else short  # it was in use when the program started


def checked_profile_storage(name: str, scope: Optional[Dict[str, str]] = None) -> Path:
    """Cloud identity is immutable and never adopts a name-based local directory."""
    if scope is None:
        return checked_profile_dir_for_email(name)
    root = PROFILES_DIR.resolve()
    # One bounded component avoids deep Chromium paths exceeding Windows limits.
    path = profile_storage_to_read(name, scope)
    for candidate in (PROFILES_DIR, path.parent, path):
        if candidate.is_symlink() or candidate.is_junction() or not candidate.resolve().is_relative_to(root):
            raise ValueError("Cloud profile storage must not contain filesystem links or escape its workspace")
    return path


def _safe_scenario_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]", "_", name.strip() or "scenario")
    return cleaned[:120]


def _scenario_path(name: str) -> Path:
    return SCENARIOS_DIR / f"{_safe_scenario_name(name)}.json"


def _scenario_file_for_name(name: str) -> Path:
    """Return the file path for a scenario name, falling back to scanning all files."""
    direct = _scenario_path(name)
    if direct.exists():
        return direct
    for path in SCENARIOS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if str(data.get("name") or path.stem) == name:
                return path
        except Exception:
            continue
    return direct


def _ensure_storage() -> bool:
    """True when this folder has just become a workspace. The demo is put only there: a deleted one does not come back."""
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    PROFILES_DIR.mkdir(exist_ok=True)
    SCENARIOS_DIR.mkdir(exist_ok=True)
    OUTPUTS_DIR.mkdir(exist_ok=True)
    new = not ACCOUNTS_FILE.exists() and not any(SCENARIOS_DIR.glob("*.json"))
    if not ACCOUNTS_FILE.exists():
        _atomic_write_text(ACCOUNTS_FILE, "[]", encoding="utf-8")
    if not SETTINGS_FILE.exists():
        _atomic_write_text(SETTINGS_FILE, "{}", encoding="utf-8")

    if new:
        _put_demo()
    return new


def _put_demo() -> None:
    """The first task of a person: made-up goods in a table for Excel, in the language of the program."""
    try:
        from app.services.ai_agent.templates import demo_scenario
        from app.ui.language import system_language

        _atomic_write_text(SCENARIOS_DIR / "demo_scenario.json", json.dumps(demo_scenario(system_language()), ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        LOGGER.exception("Failed to put the demo")


def _next_profile_name(existing: List[Dict[str, Any]]) -> str:
    """
    Pick the next available profile name: profile1, profile2, etc.
    """
    max_num = 0
    for acc in existing:
        name = str(acc.get("name") or acc.get("email") or "")
        match = re.search(r"profile[_-]?(\d+)$", name.strip().lower())
        if match:
            try:
                num = int(match.group(1))
                max_num = max(max_num, num)
            except Exception:
                continue
    return f"profile{max_num + 1}"


def init_db() -> None:
    """
    Initialize JSON storage.
    """
    _ensure_storage()
    _move_old_profile_folders()
    _move_long_team_folders()


def _load_accounts_raw(*, strict: bool = False) -> List[Dict]:
    with _STORAGE_LOCK:
        try:
            data = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8-sig"))
            if not isinstance(data, list) or not all(isinstance(entry, dict) for entry in data):
                raise ValueError("Accounts must be a list of objects")
            return data
        except FileNotFoundError:
            return []
        except Exception as exc:
            if strict:
                raise RuntimeError("Cannot update unreadable accounts.json; restore the file first") from exc
            LOGGER.exception("Failed to load accounts.json")
            return []


_ACCOUNT_LINE = json.JSONEncoder(ensure_ascii=False)


def _save_accounts_raw(accounts: List[Dict]) -> None:
    # One profile per line: indentation would switch Python to its slow encoder, and this file is
    # written whole at every change.
    payload = "[\n" + ",\n".join(map(_ACCOUNT_LINE.encode, accounts)) + "\n]"
    _atomic_write_text(ACCOUNTS_FILE, payload, encoding="utf-8")


def _normalize_account(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Return a plain dict with mandatory keys ensured; keeps all extra keys."""
    data: Dict[str, Any] = {}
    for key, val in (payload or {}).items():
        data[key] = val
    data["name"] = str(data.get("name") or "").strip()
    if not data["name"]:
        data["name"] = _next_profile_name(_load_accounts_raw())
    try:
        data["proxy_port"] = int(data["proxy_port"]) if data.get("proxy_port") not in (None, "") else None
    except Exception:
        data["proxy_port"] = None
    data["proxy_host"] = str(data.get("proxy_host") or "").strip()
    data["proxy_user"] = str(data.get("proxy_user") or "").strip()
    data["proxy_password"] = str(data.get("proxy_password") or "").strip()
    data["stage"] = "" if data.get("stage") is None else str(data.get("stage"))
    return data


@_serialized_write
def db_add_account(account: Dict[str, Any]) -> Dict[str, Any]:
    return db_add_accounts([account])[0]


@_serialized_write
def db_add_accounts(added: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Add accounts in one write: either all of them or none."""
    accounts = _load_accounts_raw(strict=True)
    ids_lower = {str(acc.get("name") or "").lower() for acc in accounts}
    # One look for every profile, and not at all others again: two thousand are added at once when somebody moves in.
    folders = {_safe_profile_name(name).casefold() for name in (str(acc.get("name") or "").strip() for acc in accounts) if name}
    result = []
    for account in added:
        normalized = _normalize_account(account)
        acc_id = str(normalized.get("name") or "")
        if acc_id and acc_id.lower() in ids_lower:
            raise ValueError("Duplicate account identifier")
        checked_profile_dir_for_email(acc_id, accounts=[])
        folder = _safe_profile_name(acc_id).casefold()
        if folder in folders:
            raise ValueError("Profile name shares another profile's browser directory; choose a distinct name")
        folders.add(folder)
        ids_lower.add(acc_id.lower())
        accounts.append(normalized)
        result.append(normalized)
    _save_accounts_raw(accounts)
    return result


def db_get_accounts() -> List[Dict[str, Any]]:
    accounts: List[Dict[str, Any]] = []
    for payload in _load_accounts_raw():
        try:
            acc = _normalize_account(payload)
            accounts.append(acc)
        except Exception:
            continue
    return accounts


@_serialized_write
def db_delete_account(account_name: str) -> None:
    accounts = _load_accounts_raw(strict=True)
    key = str(account_name or "").lower()
    filtered = [acc for acc in accounts if str(acc.get("name") or "").lower() != key]
    _save_accounts_raw(filtered)


@_serialized_write
def db_update_stage(account_name: str, stage: Optional[str]) -> None:
    accounts = _load_accounts_raw(strict=True)
    updated = []
    key = str(account_name or "").lower()
    for acc in accounts:
        if str(acc.get("name") or "").lower() == key:
            acc["stage"] = stage
        updated.append(acc)
    _save_accounts_raw(updated)


PROXY_LOST = "_proxy_lost"  # a profile that came back after a failure without its proxy, see list_rescue


def _proxy_decided(account: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    """The person has given a proxy or said that there is none: the profile may open again."""
    if "proxy_host" in updates:
        account.pop(PROXY_LOST, None)
    return account


def proxy_was_lost(name: str) -> bool:
    key = str(name or "").lower()
    return any(row.get(PROXY_LOST) is True and not row.get("proxy_host") for row in _load_accounts_raw() if str(row.get("name") or "").lower() == key)


@_serialized_write
def db_update_account(account_name: str, updates: Dict[str, Any]) -> None:
    """
    Update an account by its identifier (name), allowing all fields including name to change.
    """
    accounts = _load_accounts_raw(strict=True)
    key = str(account_name or "").lower()
    idx = next((i for i, acc in enumerate(accounts) if str(acc.get("name") or "").lower() == key), -1)
    if idx < 0:
        raise ValueError("Account not found")
    current = accounts[idx]
    merged: Dict[str, Any] = _proxy_decided({**current, **(updates or {})}, updates or {})

    delete_keys = merged.pop("__delete_keys__", []) or []
    if delete_keys:
        for k in delete_keys:
            if k == "name":
                continue
            merged.pop(k, None)

    new_name = str(merged.get("name") or "")
    for i, acc in enumerate(accounts):
        if i == idx:
            continue
        if str(acc.get("name") or "").lower() == new_name.lower():
            raise ValueError("Duplicate account identifier")

    normalized = _normalize_account(merged)
    renamed = False
    if str(normalized.get("name") or "") != str(current.get("name") or ""):
        old_profile = checked_profile_dir_for_email(str(current.get("name") or ""))
        new_profile = checked_profile_dir_for_email(str(normalized.get("name") or ""), renamed_from=str(current.get("name") or ""))
        if old_profile != new_profile:
            if new_profile.exists():
                raise ValueError("Profile storage already exists; choose a new name")
            if old_profile.exists():
                old_profile.rename(new_profile)
                renamed = True
    accounts[idx] = normalized
    try:
        _save_accounts_raw(accounts)
    except Exception:
        if renamed:
            new_profile.rename(old_profile)
        raise
    if profile_history.changes(current, normalized):
        profile_history.record_changes(profile_dir_for_email(str(normalized.get("name") or "")), current, normalized)


@_serialized_write
def db_change_accounts(changes: Dict[str, Dict[str, Any]]) -> None:
    """Change fields of many accounts in one write: either all of them change or none. Names stay."""
    if any("name" in updates for updates in changes.values()):
        raise ValueError("Profiles are renamed one at a time")
    accounts = _load_accounts_raw(strict=True)
    wanted = {str(name).lower(): updates for name, updates in changes.items()}
    found = 0
    for index, account in enumerate(accounts):
        updates = wanted.get(str(account.get("name") or "").lower())
        if updates is not None:
            accounts[index] = _normalize_account(_proxy_decided({**account, **updates}, updates))
            found += 1
    if found != len(wanted):
        raise ValueError("Account not found")
    _save_accounts_raw(accounts)


_settings_read: Optional[Tuple[Tuple, Dict[str, str]]] = None  # a saved file is a new one, so its stamp differs


def _load_settings(*, strict: bool = False) -> Dict[str, str]:
    global _settings_read
    with _STORAGE_LOCK:
        try:
            state = SETTINGS_FILE.stat()
            stamp = (str(SETTINGS_FILE), state.st_ino, state.st_mtime_ns, state.st_size)
            if _settings_read is None or _settings_read[0] != stamp:
                text = SETTINGS_FILE.read_text(encoding="utf-8-sig")
                data = json.loads(text)
                if not isinstance(data, dict):
                    raise ValueError("Settings must be an object")
                _settings_read = (stamp, data)
            # The list of profiles asks for settings many times at every change. Callers may change what they get.
            return copy.deepcopy(_settings_read[1])
        except FileNotFoundError:
            return {}
        except Exception as exc:
            if strict:
                raise RuntimeError("Cannot update unreadable settings.json; restore the file first") from exc
            LOGGER.exception("Failed to load settings.json")
            return {}


def _save_settings(settings: Dict[str, str]) -> None:
    payload = json.dumps(settings, ensure_ascii=False, indent=2)
    _atomic_write_text(SETTINGS_FILE, payload, encoding="utf-8")


def _atomic_write_text(path: Path, content: str, *, encoding: str = "utf-8") -> None:
    """
    Write text to a temp file and atomically replace the target.
    This avoids partially-written JSON on crashes or concurrent writes.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=path.name, dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except Exception:
            pass


def db_get_setting(key: str) -> Optional[str]:
    settings = _load_settings()
    val = settings.get(key)
    if val is None:
        return None
    return str(val)


@_serialized_write
def db_set_settings(values: Dict[str, str]) -> None:
    settings = _load_settings(strict=True)
    settings.update(values)
    _save_settings(settings)


def db_set_setting(key: str, value: str) -> None:
    db_set_settings({key: value})


def db_get_camoufox_defaults() -> Dict[str, Any]:
    raw = db_get_setting("camoufox_defaults")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                combined = dict(CAMOUFOX_DEFAULTS)
                combined.update({k: data.get(k) for k in CAMOUFOX_DEFAULTS.keys() if k in data})
                return combined
        except Exception:
            pass
    return dict(CAMOUFOX_DEFAULTS)


def db_set_camoufox_defaults(settings: Dict[str, Any]) -> None:
    merged = dict(CAMOUFOX_DEFAULTS)
    for key in CAMOUFOX_DEFAULTS.keys():
        if key in settings:
            merged[key] = settings[key]
    db_set_setting("camoufox_defaults", json.dumps(merged, ensure_ascii=False))


def db_get_browser_engine() -> str:
    """For new profiles: what the person has chosen, otherwise Glint. An old profile without a saved browser is always Camoufox."""
    raw = (db_get_setting("browser_engine") or "").strip().lower()
    if raw in BROWSER_ENGINES:
        return raw
    from app.core.video_card import has_video_card

    return "native" if has_video_card() else DEFAULT_BROWSER_ENGINE


def db_set_browser_engine(engine: str) -> None:
    normalized = str(engine or "").strip().lower()
    if normalized not in BROWSER_ENGINES:
        normalized = DEFAULT_BROWSER_ENGINE
    db_set_setting("browser_engine", normalized)


def browser_settings_key(engine: str) -> str:
    if engine == "native":
        return "native_settings"
    return "cloakbrowser_settings" if engine == "cloakbrowser" else "camoufox_settings"


def db_get_native_defaults() -> Dict[str, Any]:
    raw = db_get_setting("native_defaults")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return {**NATIVE_DEFAULTS, **{key: data[key] for key in NATIVE_DEFAULTS if key in data}}
        except (ValueError, TypeError):
            pass
    return dict(NATIVE_DEFAULTS)


def db_set_native_defaults(settings: Dict[str, Any]) -> None:
    merged = {**NATIVE_DEFAULTS, **{key: settings[key] for key in NATIVE_DEFAULTS if key in settings}}
    db_set_setting("native_defaults", json.dumps(merged, ensure_ascii=False))


def db_get_cloakbrowser_defaults() -> Dict[str, Any]:
    raw = db_get_setting("cloakbrowser_defaults")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                combined = dict(CLOAKBROWSER_DEFAULTS)
                combined.update({k: data.get(k) for k in CLOAKBROWSER_DEFAULTS.keys() if k in data})
                return combined
        except Exception:
            pass
    return dict(CLOAKBROWSER_DEFAULTS)


def db_set_cloakbrowser_defaults(settings: Dict[str, Any]) -> None:
    merged = dict(CLOAKBROWSER_DEFAULTS)
    for key in CLOAKBROWSER_DEFAULTS.keys():
        if key in settings:
            merged[key] = settings[key]
    db_set_setting("cloakbrowser_defaults", json.dumps(merged, ensure_ascii=False))


def db_get_selector_indices() -> Dict[str, int]:
    settings = _load_settings()
    mapping = settings.get("selector_indices")
    if isinstance(mapping, dict):
        try:
            return {str(k): int(v) for k, v in mapping.items()}
        except Exception:
            return {}
    return {}


def db_get_selector_index(selector: str) -> Optional[int]:
    mapping = db_get_selector_indices()
    val = mapping.get(selector)
    if val is None:
        return None
    try:
        return int(val)
    except Exception:
        return None


@_serialized_write
def db_set_selector_index(selector: str, index: int) -> None:
    settings = _load_settings(strict=True)
    mapping = settings.get("selector_indices")
    if not isinstance(mapping, dict):
        mapping = {}
    try:
        mapping[str(selector)] = int(index)
    except Exception:
        mapping[str(selector)] = index
    settings["selector_indices"] = mapping
    _save_settings(settings)


@_serialized_write
def db_set_selector_indices(mapping: Dict[str, int]) -> None:
    if not isinstance(mapping, dict):
        return
    try:
        normalized = {str(k): int(v) for k, v in mapping.items()}
    except Exception:
        normalized = {str(k): v for k, v in mapping.items()}
    settings = _load_settings(strict=True)
    settings["selector_indices"] = normalized
    _save_settings(settings)


@_serialized_write
def db_delete_selector_index(selector: str) -> None:
    settings = _load_settings(strict=True)
    mapping = settings.get("selector_indices")
    if not isinstance(mapping, dict):
        return
    mapping.pop(str(selector), None)
    settings["selector_indices"] = mapping
    _save_settings(settings)


def db_get_scenarios() -> List[Scenario]:
    scenarios: List[Scenario] = []
    for path in sorted(SCENARIOS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            name = str(data.get("name") or path.stem)
            steps = data.get("steps") or []
            desc = data.get("description")
            scenarios.append(Scenario(name=name, steps=steps, description=desc))
        except Exception:
            continue
    scenarios.sort(key=lambda s: s.name)
    return scenarios


def db_get_scenario(name: str) -> Optional[Scenario]:
    path = _scenario_file_for_name(name)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        steps = data.get("steps") or []
        desc = data.get("description")
        real_name = data.get("name") or name
        return Scenario(name=str(real_name), steps=steps, description=desc)
    except Exception:
        return None


def db_get_scenario_path(name: str) -> Path:
    """
    Return the JSON file path for a scenario name, scanning existing scenario files
    when necessary (e.g. if the file name differs from the stored scenario name).
    """
    return _scenario_file_for_name(name)


@_serialized_write
def db_save_scenario(name: str, steps: List[Dict], description: Optional[str] = None) -> None:
    existing = _scenario_file_for_name(name)
    path = existing if existing.exists() else _scenario_path(name)
    payload = {"name": name, "description": description, "steps": steps or []}
    _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2))


@_serialized_write
def db_delete_scenario(name: str) -> None:
    path = _scenario_file_for_name(name)
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def cleanup_profiles(accounts: List[Dict[str, Any]]) -> None:
    existing = {_safe_profile_name(str(acc.get("name") or acc.get("email") or "")) for acc in accounts}
    existing.add(".cloud")
    for item in PROFILES_DIR.iterdir():
        if item.is_dir() and item.name not in existing:
            shutil.rmtree(item, ignore_errors=True)


def delete_profile_for_account(name: str) -> None:
    path = checked_profile_dir_for_email(name)
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def clear_profile_cookies(name: str) -> bool:
    """
    Remove the entire profile directory to reset cookies/storage without deleting the account.
    """
    profile_path = checked_profile_dir_for_email(name)
    if not profile_path.exists():
        return False

    try:
        shutil.rmtree(profile_path)
    except OSError as exc:
        raise RuntimeError(f"Cannot remove profile directory {profile_path}: {exc}") from exc
    return True

# Backward compatibility name
delete_profile_for_email = delete_profile_for_account
