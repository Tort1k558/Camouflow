import json
import logging
import random
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

Fingerprint = Any


def _import_fingerprint_types():
    from browserforge.fingerprints.generator import Fingerprint, NavigatorFingerprint, ScreenFingerprint

    return Fingerprint, NavigatorFingerprint, ScreenFingerprint


def _generate_fingerprint(*args, **kwargs):
    from camoufox.fingerprints import generate_fingerprint

    return generate_fingerprint(*args, **kwargs)


def _sample_webgl(*args, **kwargs):
    from camoufox.webgl.sample import sample_webgl

    return sample_webgl(*args, **kwargs)

_FINGERPRINT_FILE = "camoufox_fingerprint.json"
_SCHEMA_VERSION = 3


def _fingerprint_path(profile_dir: Path) -> Path:
    return Path(profile_dir) / _FINGERPRINT_FILE


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _fingerprint_from_dict(payload: Dict) -> Fingerprint:
    FingerprintCls, NavigatorFingerprint, ScreenFingerprint = _import_fingerprint_types()
    screen_raw = payload.get("screen") or {}
    navigator_raw = payload.get("navigator") or {}
    if "screenY" in screen_raw:
        from camoufox.fingerprints import ExtendedScreen
        screen = ExtendedScreen(**screen_raw)
    else:
        screen = ScreenFingerprint(**screen_raw)
    navigator = NavigatorFingerprint(**navigator_raw)
    return FingerprintCls(
        screen=screen,
        navigator=navigator,
        headers=dict(payload.get("headers") or {}),
        videoCodecs=dict(payload.get("videoCodecs") or {}),
        audioCodecs=dict(payload.get("audioCodecs") or {}),
        pluginsData=dict(payload.get("pluginsData") or {}),
        battery=payload.get("battery"),
        videoCard=payload.get("videoCard"),
        # Camoufox/browserforge currently serializes this field as a mapping
        # (speakers/micros/webcams). Converting it to a list on every reload
        # changes the profile fingerprint between launches.
        multimediaDevices=payload.get("multimediaDevices") or [],
        fonts=list(payload.get("fonts") or []),
        mockWebRTC=payload.get("mockWebRTC"),
        slim=payload.get("slim"),
    )


def _stable_overrides_from_dict(payload: Dict) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    overrides: Dict[str, Any] = {}
    for key in ("window.history.length", "fonts:spacing_seed", "canvas:aaOffset", "audio:seed"):
        value = payload.get(key)
        if isinstance(value, (int, float)):
            overrides[key] = int(value)
    if _is_seed(payload.get("canvas:seed")):
        overrides["canvas:seed"] = payload["canvas:seed"]
    fonts, voices = payload.get("fonts"), payload.get("voices")
    if isinstance(fonts, list) and fonts and all(isinstance(item, str) and item for item in fonts):
        overrides["fonts"] = list(fonts)
    if isinstance(voices, list) and all(isinstance(item, dict) and item.get("name") for item in voices):
        overrides["voices"] = [dict(item) for item in voices]
    return overrides


def _is_seed(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value <= 4_294_967_295


def _pin_random_choices(fp: Fingerprint, overrides: Dict[str, Any]) -> Dict[str, Any]:
    """Choose once everything the wrapper would otherwise draw again on every launch.

    Fonts, voices and seeds that change between launches look like a different computer.
    Returns only the values that were missing.
    """
    from camoufox.fingerprints import _generate_random_font_subset, _generate_random_voice_subset

    os_name = {"win": "windows", "mac": "macos", "lin": "linux"}[_target_os_from_user_agent(fp.navigator.userAgent)]
    created: Dict[str, Any] = {}
    for key in ("audio:seed", "canvas:seed"):
        if key not in overrides:
            created[key] = random.randint(1, 4_294_967_295)
    if "fonts" not in overrides:
        created["fonts"] = list(_generate_random_font_subset(os_name))
    if "voices" not in overrides:
        created["voices"] = list(_generate_random_voice_subset(os_name, getattr(fp.navigator, "language", None)))
    return created


def _pin_window_position(fp: Fingerprint) -> bool:
    """Fix window.screenY inside the fingerprint. Passing it as an override would switch off
    the wrapper's screen-size corrections. Returns whether the fingerprint changed."""
    screen = fp.screen
    windowed = (screen.screenX or 0) not in range(-50, 51)  # the wrapper's own rule
    saved = getattr(screen, "screenY", None)
    if saved is not None and (saved or not windowed):
        return False
    from camoufox.fingerprints import ExtendedScreen

    position = screen.screenX or 0
    if windowed:
        space = screen.availHeight - screen.outerHeight
        position = random.randrange(min(0, space), max(0, space)) if space and saved is None else 0
        # The wrapper takes 0 for a missing value and draws a new position at every launch.
        position = position or 1
    values = {field.name: getattr(screen, field.name) for field in fields(screen)}
    fp.screen = ExtendedScreen(**{**values, "screenY": position})
    return True


def _spacing(seed: int) -> float:
    """The share of the largest letter spacing (0.1 px) that Camoufox makes of a seed; checked against its measured text."""
    return ((seed * 1103515245 + 12345) & 0x7FFFFFFF) / 2 ** 31


def _spacing_seed(profile_dir: Path) -> int:
    """A seed whose spacing is far from those of the other profiles here.

    Canvas text of Camoufox differs only by this spacing, and the browser rounds it so coarsely that
    short text has about nineteen drawings. Random seeds gave two profiles the same one too often.
    """
    taken = []
    for path in Path(profile_dir).parent.glob(f"*/{_FINGERPRINT_FILE}"):
        try:
            taken.append(_spacing(int(json.loads(path.read_text(encoding="utf-8"))["overrides"]["fonts:spacing_seed"])))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    # The farthest of some random ones: always the farthest of all would be the same on every computer.
    return max((random.randint(1, 1_073_741_823) for _ in range(40)),
               key=lambda seed: min((abs(_spacing(seed) - other) for other in taken), default=0))


def _generate_stable_overrides(profile_dir: Path) -> Dict[str, int]:
    return {
        "window.history.length": random.randint(1, 5),
        "fonts:spacing_seed": _spacing_seed(profile_dir),
        "canvas:aaOffset": random.randint(-50, 50),
        "audio:seed": random.randint(1, 4_294_967_295),
    }


def _target_os_from_user_agent(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if "windows" in ua:
        return "win"
    if "mac" in ua:
        return "mac"
    return "lin"


def _webgl_pair_from_dict(payload: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    if not isinstance(payload, dict):
        return None
    vendor = str(payload.get("webgl_vendor") or "").strip()
    renderer = str(payload.get("webgl_renderer") or "").strip()
    if vendor and renderer:
        return vendor, renderer
    return None


def _generate_webgl_pair(user_agent: str) -> Optional[Tuple[str, str]]:
    try:
        data = _sample_webgl(_target_os_from_user_agent(user_agent))
    except Exception:
        return None
    vendor = str(data.get("webGl:vendor") or "").strip()
    renderer = str(data.get("webGl:renderer") or "").strip()
    if vendor and renderer:
        if not _webgl_pair_matches_user_agent(user_agent, renderer):
            return None
        return vendor, renderer
    return None


def _webgl_pair_matches_user_agent(user_agent: str, renderer: str) -> bool:
    # Firefox reports "Intel Mac OS X" on Apple silicon too, so only an explicit ARM
    # platform rules anything out.
    ua = (user_agent or "").lower()
    renderer_l = (renderer or "").lower()
    if "macintosh" in ua and ("arm" in ua or "aarch" in ua) and "intel" in renderer_l:
        return False
    return True


def _fingerprint_gpu_matches_ua(fp: Fingerprint) -> bool:
    renderer = ""
    if getattr(fp, "videoCard", None):
        renderer = str(getattr(fp.videoCard, "renderer", "") or "")
    return _webgl_pair_matches_user_agent(fp.navigator.userAgent, renderer)


def load_or_create_profile_fingerprint_bundle(
    profile_dir: Path,
    *,
    os_payload: Optional[object] = None,
    window: Optional[tuple[int, int]] = None,
    logger: Optional[logging.Logger] = None,
) -> Tuple[Fingerprint, Dict[str, Any], Optional[Tuple[str, str]]]:
    """
    Generate a Camoufox-style fingerprint and persist it per profile, along with
    stable overrides used to keep per-profile randomness consistent.
    """
    profile_dir = Path(profile_dir)
    profile_dir.mkdir(parents=True, exist_ok=True)
    path = _fingerprint_path(profile_dir)

    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or int(data.get("version") or 0) != _SCHEMA_VERSION:
                raise ValueError("Unsupported fingerprint schema")
            fp_raw = data.get("fingerprint")
            if not isinstance(fp_raw, dict):
                raise ValueError("Fingerprint payload missing")
            overrides = _stable_overrides_from_dict(data.get("overrides") or {})
            fp = _fingerprint_from_dict(fp_raw)
            requested_os = [os_payload] if isinstance(os_payload, str) else os_payload
            actual_os = {"win": "windows", "mac": "macos", "lin": "linux"}[_target_os_from_user_agent(fp.navigator.userAgent)]
            if requested_os and actual_os not in requested_os:
                raise ValueError("Profile OS changed; regenerating its fingerprint")
            if _fingerprint_gpu_matches_ua(fp):
                missing = _pin_random_choices(fp, overrides)
                moved = _pin_window_position(fp)
                if _webgl_pair_from_dict(data.get("overrides") or {}) is None:
                    # Without a saved pair the wrapper draws another graphics card on every launch.
                    pair = _generate_webgl_pair(fp.navigator.userAgent)
                    if pair:
                        missing.update(webgl_vendor=pair[0], webgl_renderer=pair[1])
                if missing or moved:
                    overrides.update({key: value for key, value in missing.items() if not key.startswith("webgl_")})
                    data.setdefault("overrides", {}).update(missing)
                    data["fingerprint"] = asdict(fp)
                    _write_json(path, data)
                if window and (fp.screen.outerWidth, fp.screen.outerHeight) != window:
                    from camoufox.fingerprints import handle_window_size
                    fp.screen.screenX = 0
                    handle_window_size(fp, *window)
                    data["fingerprint"] = asdict(fp)
                    _write_json(path, data)
                return (
                    fp,
                    overrides,
                    _webgl_pair_from_dict(data.get("overrides") or {}),
                )
            if logger:
                logger.warning("Fingerprint GPU mismatch for %s; regenerating", str(profile_dir))
        except Exception as exc:
            if logger:
                logger.warning("Failed to load Camoufox fingerprint from %s: %s", str(path), exc)

    fp = _generate_fingerprint(window=window, os=os_payload)
    for _ in range(4):
        if _fingerprint_gpu_matches_ua(fp):
            break
        fp = _generate_fingerprint(window=window, os=os_payload)
    overrides = _generate_stable_overrides(profile_dir)
    overrides.update(_pin_random_choices(fp, overrides))
    _pin_window_position(fp)
    webgl_pair = _generate_webgl_pair(fp.navigator.userAgent)
    if webgl_pair:
        overrides["webgl_vendor"] = webgl_pair[0]
        overrides["webgl_renderer"] = webgl_pair[1]
    payload = {
        "version": _SCHEMA_VERSION,
        "fingerprint": asdict(fp),
        "overrides": overrides,
    }
    _write_json(path, payload)
    if logger:
        logger.info("Camoufox fingerprint saved to %s", str(path))
    return fp, overrides, webgl_pair


def load_or_create_profile_fingerprint(
    profile_dir: Path,
    *,
    os_payload: Optional[object] = None,
    window: Optional[tuple[int, int]] = None,
    logger: Optional[logging.Logger] = None,
) -> Fingerprint:
    """
    Generate a Camoufox-style fingerprint and persist it per profile.
    """
    fp, _, _ = load_or_create_profile_fingerprint_bundle(
        profile_dir,
        os_payload=os_payload,
        window=window,
        logger=logger,
    )
    return fp
