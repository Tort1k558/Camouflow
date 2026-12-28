"""Which graphics card and display scale a Glint profile reports.

Both stay believable because little is invented. The card is another one of the same generation,
so what a page can measure (WebGPU architecture, WebGL limits, drawing) still fits the name. The
scale is real: Chromium draws the whole browser with it, as on a computer set to 125%.
Sound is left alone: Glint returns the same values as ordinary Chrome.
"""

from __future__ import annotations

import os
import re

# Cards by PCI device id, one group per generation (names as Windows drivers report them).
_GENERATIONS: dict[str, tuple[dict[str, tuple[str, ...]], ...]] = {
    "1002": (
        {"73ff": ("AMD Radeon RX 6600", "AMD Radeon RX 6600 XT"), "73ef": ("AMD Radeon RX 6650 XT",),
         "73df": ("AMD Radeon RX 6700 XT", "AMD Radeon RX 6750 XT", "AMD Radeon RX 6700"), "73bf": ("AMD Radeon RX 6800", "AMD Radeon RX 6800 XT", "AMD Radeon RX 6900 XT"),
         "73a5": ("AMD Radeon RX 6950 XT",), "743f": ("AMD Radeon RX 6500 XT", "AMD Radeon RX 6400")},
        {"7480": ("AMD Radeon RX 7600", "AMD Radeon RX 7600 XT"), "747e": ("AMD Radeon RX 7700 XT", "AMD Radeon RX 7800 XT"),
         "744c": ("AMD Radeon RX 7900 XT", "AMD Radeon RX 7900 XTX")},
        {"67df": ("Radeon RX 570 Series", "Radeon RX 580 Series")},
    ),
    # Laptops and desktops apart. Every group is one architecture of WebGPU (gpu_info.json of Chromium).
    "8086": (
        {"1916": ("Intel(R) HD Graphics 520",), "5916": ("Intel(R) HD Graphics 620",), "5917": ("Intel(R) UHD Graphics 620",), "3ea0": ("Intel(R) UHD Graphics 620",)},
        {"191b": ("Intel(R) HD Graphics 530",), "591b": ("Intel(R) HD Graphics 630",), "3e9b": ("Intel(R) UHD Graphics 630",), "9bc4": ("Intel(R) UHD Graphics 630",)},
        {"1912": ("Intel(R) HD Graphics 530",), "5912": ("Intel(R) HD Graphics 630",), "3e92": ("Intel(R) UHD Graphics 630",), "3e98": ("Intel(R) UHD Graphics 630",),
         "9bc5": ("Intel(R) UHD Graphics 630",), "9bc8": ("Intel(R) UHD Graphics 630",)},
        {"9a49": ("Intel(R) Iris(R) Xe Graphics",), "46a6": ("Intel(R) Iris(R) Xe Graphics",), "46a8": ("Intel(R) Iris(R) Xe Graphics",),
         "a7a0": ("Intel(R) Iris(R) Xe Graphics",), "a7a1": ("Intel(R) Iris(R) Xe Graphics",)},
        {"4692": ("Intel(R) UHD Graphics 730",), "a782": ("Intel(R) UHD Graphics 730",), "4680": ("Intel(R) UHD Graphics 770",), "a780": ("Intel(R) UHD Graphics 770",)},
    ),
    "10de": (
        {"1b06": ("NVIDIA GeForce GTX 1080 Ti",), "1b80": ("NVIDIA GeForce GTX 1080",), "1b81": ("NVIDIA GeForce GTX 1070",),
         "1b82": ("NVIDIA GeForce GTX 1070 Ti",), "1c03": ("NVIDIA GeForce GTX 1060 6GB",), "1c82": ("NVIDIA GeForce GTX 1050 Ti",)},
        {"2184": ("NVIDIA GeForce GTX 1660",), "2182": ("NVIDIA GeForce GTX 1660 Ti",), "21c4": ("NVIDIA GeForce GTX 1660 SUPER",),
         "2187": ("NVIDIA GeForce GTX 1650 SUPER",), "1f82": ("NVIDIA GeForce GTX 1650",)},
        {"1f08": ("NVIDIA GeForce RTX 2060",), "1f06": ("NVIDIA GeForce RTX 2060 SUPER",), "1f02": ("NVIDIA GeForce RTX 2070",),
         "1e84": ("NVIDIA GeForce RTX 2070 SUPER",), "1e82": ("NVIDIA GeForce RTX 2080",)},
        {"2503": ("NVIDIA GeForce RTX 3060",), "2504": ("NVIDIA GeForce RTX 3060",), "2486": ("NVIDIA GeForce RTX 3060 Ti",),
         "2484": ("NVIDIA GeForce RTX 3070",), "2482": ("NVIDIA GeForce RTX 3070 Ti",), "2206": ("NVIDIA GeForce RTX 3080",)},
        {"2882": ("NVIDIA GeForce RTX 4060",), "2803": ("NVIDIA GeForce RTX 4060 Ti",), "2786": ("NVIDIA GeForce RTX 4070",),
         "2783": ("NVIDIA GeForce RTX 4070 SUPER",), "2782": ("NVIDIA GeForce RTX 4070 Ti",), "2704": ("NVIDIA GeForce RTX 4080",)},
    ),
}
_SMALLEST = (1280, 720)  # what must be left of the screen for ordinary sites


def host_gpu() -> tuple[str, str]:
    """PCI vendor and device of the card that drives the main screen, or empty strings."""
    if os.name != "nt":
        return "", ""
    try:
        import ctypes
        from ctypes import wintypes

        class Device(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("name", wintypes.WCHAR * 32), ("text", wintypes.WCHAR * 128),
                        ("flags", wintypes.DWORD), ("id", wintypes.WCHAR * 128), ("key", wintypes.WCHAR * 128)]

        for index in range(32):
            device = Device(cb=ctypes.sizeof(Device))
            if not ctypes.windll.user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
                break
            found = re.match(r"PCI\\VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", device.id, re.IGNORECASE)
            if found and device.flags & 4:  # the primary one
                return found[1].lower(), found[2].lower()
    except (AttributeError, OSError, ImportError):
        pass
    return "", ""


def gpu_choices(host: tuple[str, str]) -> list[tuple[str, str]]:
    """Device id and name of every card that this one can be reported as; empty if it is not known."""
    for generation in _GENERATIONS.get(host[0], ()):
        if host[1] in generation:
            return [(device, name) for device, names in generation.items() for name in names]
    return []


def gpu_argument(host: tuple[str, str], reported: str) -> str:
    """The switch, or nothing if the profile has moved to a computer with a card of another generation."""
    for device, name in gpu_choices(host):
        if f"{device}:{name}" == reported:
            return f"--camouflow-gpu=0000{host[1].upper()}>0000{device.upper()}>{name}"
    return ""


def scale_choices(screen: tuple[int, int, int, float]) -> list[int]:
    """Scales in percent, repeated by how common they are. 0 is the scale of this computer.

    Never smaller than the person has chosen: the browser must stay readable.
    """
    width, height, _, own = screen
    result = [0, 0, 0]
    for step, weight in ((25, 2), (50, 1)):
        scale = round(own * 100) + step
        if scale % 25 == 0 and width * own * 100 / scale >= _SMALLEST[0] and height * own * 100 / scale >= _SMALLEST[1]:
            result += [scale] * weight
    return result


def scaled_screen(screen: tuple[int, int, int, float], scale: int) -> tuple[int, int, int, float]:
    """The same monitor as a page sees it at another scale."""
    if not scale:
        return screen
    width, height, taskbar, own = screen
    factor = own * 100 / scale
    return round(width * factor), round(height * factor), round(taskbar * factor), scale / 100
