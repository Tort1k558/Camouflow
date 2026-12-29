"""The computer that sites see in a Glint profile, in words for its settings, and the choice of another one."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

CHOSEN = ".chosen"  # beside the device: the person has chosen it and the team has not got it yet


def _host_card() -> str:
    """The name of the card of this computer as Windows knows it."""
    if os.name != "nt":
        return ""
    import ctypes
    from ctypes import wintypes

    class Device(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("name", wintypes.WCHAR * 32), ("text", wintypes.WCHAR * 128),
                    ("flags", wintypes.DWORD), ("id", wintypes.WCHAR * 128), ("key", wintypes.WCHAR * 128)]

    for index in range(32):
        device = Device(cb=ctypes.sizeof(Device))
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
            break
        if device.flags & 4 and device.id.upper().startswith("PCI"):
            return str(device.text)
    return ""


def _checked(data: Any) -> Optional[Dict[str, Any]]:
    from app.core.glint_launch import GlintDevice

    try:
        device = GlintDevice(**{field.name: data[field.name] for field in fields(GlintDevice) if field.name in data})
        return asdict(device) if device.valid else None
    except (KeyError, TypeError, ValueError):
        return None


def read(profile_root: Path) -> Optional[Dict[str, Any]]:
    from app.core.glint_launch import DEVICE_FILE

    try:
        return _checked(json.loads((Path(profile_root) / DEVICE_FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def take(profile_root: Path, device: Mapping[str, Any]) -> bool:
    """The device that colleagues use. One that was chosen here and nobody has seen yet stays."""
    from app.core.glint_launch import DEVICE_FILE

    new, path = _checked(device), Path(profile_root) / DEVICE_FILE
    if new is None or path.with_suffix(CHOSEN).exists() or new == read(profile_root):
        return False
    if path.exists():
        path.with_suffix(".previous").write_bytes(path.read_bytes())
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"schema": 1, **new}), encoding="utf-8")
    os.replace(temporary, path)
    return True


def sent(profile_root: Path) -> None:
    from app.core.glint_launch import DEVICE_FILE

    (Path(profile_root) / DEVICE_FILE).with_suffix(CHOSEN).unlink(missing_ok=True)


def about(profile_root: Path, settings: Mapping[str, Any]) -> Dict[str, str]:
    """Empty before the first opening: the device is chosen then."""
    from app.core import glint_device, glint_launch
    from app.core.native.configuration import NativeConfiguration

    data = read(profile_root)
    if data is None:
        return {}
    device = glint_launch.GlintDevice(**data)
    told = {"threads": str(device.threads), "memory": str(device.memory)}
    same_generation = device.gpu and glint_device.gpu_argument(glint_device.host_gpu(), device.gpu)
    told["card"] = device.gpu.partition(":")[2] if same_generation else _host_card()
    try:
        own = NativeConfiguration.from_settings(dict(glint_launch.usable_settings(dict(settings))[0]))
        default = own.environment == "desktop" and (own.width, own.height, own.device_scale_factor) == (1366, 768, 1)
    except (ValueError, TypeError):
        default = True
    if default:
        width, height, _taskbar, scale = glint_device.scaled_screen(glint_launch.host_screen(), device.scale)
        told["screen"] = f"{width} × {height}" + (f", {round(scale * 100)}%" if round(scale * 100) != 100 else "")
    else:
        told["screen"] = f"{own.width} × {own.height}"
    return told


def choose_another(profile_root: Path, executable: Path) -> bool:
    """A new device at once, so that the person sees it. The previous one stays beside it as a file.

    False when only the drawing of text could change: a small computer without a video card has nothing else to choose from.
    """
    from app.core import glint_install, glint_launch

    path = Path(profile_root) / glint_launch.DEVICE_FILE
    before = path.read_bytes()
    known = json.loads(before)
    seen = [known.get(key) for key in ("gpu", "threads", "memory", "scale")]
    path.with_suffix(".previous").write_bytes(before)
    whole, chrome = glint_install.supports_whole_device(executable), glint_install.supports_chrome_name(executable)
    fonts = glint_install.supports_windows_fonts(executable)
    try:
        different = False
        for _ in range(20):  # the cards of one generation are few: the same one may come again
            path.unlink(missing_ok=True)
            device = glint_launch.profile_device(profile_root, None, whole, chrome, fonts)
            different = [device.gpu, device.threads, device.memory, device.scale] != seen
            if different:
                break
        path.with_suffix(CHOSEN).touch()
        return different
    except Exception:
        path.write_bytes(before)
        raise
