"""How a real Glint profile is launched, on top of the reviewed engine configuration.

Verification runs use NativeConfiguration directly and keep its explicit environment. A profile a
person opens must instead match its proxy exit, use the real window and keep WebRTC inside the proxy.
"""

from __future__ import annotations

import json
import os
import shutil
import random
import re
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from .glint_device import gpu_argument, gpu_choices, host_gpu, scale_choices
from .native.configuration import NativeConfiguration
from .ordinary_defaults import CHROMIUM_WITHOUT, GLINT_ATTENDED, GLINT_ATTENDED_WITHOUT, GLINT_WITH

_EMULATED_GEOMETRY = ("viewport", "screen", "device_scale_factor", "is_mobile")
_GEOMETRY_NOTES = ("Document width differs", "Document height differs", "Document dpr differs",
                   "Document screen width differs", "Document screen height differs")

DEVICE_FILE = "glint-device.json"
# Hundredths. Windows computers differ here: the ClearType tuner and the display set both values.
_GAMMA = range(100, 221, 5)
_CONTRAST = range(0, 101, 5)
# Processor threads and the memory browsers report for them, as sold in ordinary computers.
_HARDWARE = ((4, 8), (4, 16), (6, 8), (6, 16), (8, 8), (8, 16), (12, 8), (12, 16), (16, 16))


_LOCALE = re.compile(r"[a-z]{2,3}-[A-Z]{2}")


def computer_locale() -> str:
    """The language of Windows as browsers write it, or nothing when it has no country."""
    from PyQt6.QtCore import QLocale

    name = QLocale.system().name().replace("_", "-")
    return name if _LOCALE.fullmatch(name) else ""


@dataclass(frozen=True)
class GlintDevice:
    """What distinguishes one profile from another on the same computer."""

    text_gamma: int
    text_contrast: int
    threads: int
    memory: int
    # Profiles made before Glint 1.1 have neither and keep the card and scale of the computer.
    gpu: str = ""
    scale: int = 0
    # Whether the browser introduces itself as Google Chrome (since Glint 1.2) or only as Chromium.
    chrome: bool = False
    # The language of the computer, for starts without a proxy. Profiles made before 0.10.14 have none and stay English.
    locale: str = ""
    # Sites see the fonts of Windows only (since Glint 1.4). The own fonts of a computer are the same in all its profiles
    # and nowhere else. Profiles made before keep what sites have already seen.
    windows_fonts: bool = False

    @property
    def valid(self) -> bool:
        return (type(self.chrome) is bool and type(self.windows_fonts) is bool and type(self.locale) is str and (not self.locale or _LOCALE.fullmatch(self.locale) is not None) and type(self.gpu) is str and len(self.gpu) <= 80 and type(self.scale) is int and (self.scale == 0 or self.scale in range(100, 501, 25))
                and all(type(value) is int for value in (self.text_gamma, self.text_contrast, self.threads, self.memory))
                and self.text_gamma in _GAMMA and self.text_contrast in _CONTRAST and (self.threads, self.memory) in _HARDWARE)


def _text_settings(profile_root: Path) -> tuple[int, int]:
    """Gamma and contrast far from those of the other profiles here: close ones can draw the same canvas."""
    taken = []
    for path in Path(profile_root).parent.glob(f"*/{DEVICE_FILE}"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            taken.append((int(data["text_gamma"]), int(data["text_contrast"])))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    free = [(gamma, contrast) for gamma in _GAMMA for contrast in _CONTRAST]
    random.shuffle(free)
    # A few at random and then the farthest: always taking the farthest would give every computer the same corners.
    return max(free[:40], key=lambda pair: min((abs(pair[0] - gamma) + abs(pair[1] - contrast) for gamma, contrast in taken), default=0))


def profile_device(profile_root: Path, host_threads: int | None = None, whole: bool = False, chrome: bool = False, windows_fonts: bool = False) -> GlintDevice:
    """The device of one profile, chosen once.

    Canvas text differs between profiles because it is drawn differently. Changing pixels after
    drawing would be visible to a page that reads back an image it has just written. Hardware is
    never above this computer's: a page can measure that a claimed core does not exist.
    `whole` also chooses a graphics card and a display scale, `chrome` the name of ordinary Chrome;
    the browser must support them. A name that sites have already seen does not change.
    """
    path = Path(profile_root) / DEVICE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        device = GlintDevice(**{field.name: data[field.name] for field in fields(GlintDevice) if field.name in data or field.name not in ("gpu", "scale", "chrome", "locale", "windows_fonts")})
        if device.valid:
            return device
    except (OSError, ValueError, KeyError, TypeError):
        pass
    available = host_threads or os.cpu_count() or 4
    threads, memory = random.choice([pair for pair in _HARDWARE if pair[0] <= available] or [_HARDWARE[0]])
    device = GlintDevice(*_text_settings(profile_root), threads, memory, chrome=chrome, locale=computer_locale(), windows_fonts=windows_fonts)
    if whole:
        cards = [f"{identifier}:{name}" for identifier, name in gpu_choices(host_gpu())]
        device = replace(device, gpu=random.choice(cards or [""]), scale=random.choice(scale_choices(host_screen())))
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"schema": 1, **asdict(device)}), encoding="utf-8")
    os.replace(temporary, path)
    return device


def set_aside_unfinished(directory: Path) -> Path | None:
    """Move away browser data of a first start that never finished, so that the profile can start again.

    Chromium writes "Last Version" when it has started. Without it the browser was stopped while
    creating the profile: nobody could have used it, but every later start would be refused.
    Nothing is deleted.
    """
    directory = Path(directory)
    if directory.is_symlink() or (directory / "Last Version").exists() or not any((directory / name).exists() for name in ("Default", "Local State")):
        return None
    if (directory / "Default/Network/Cookies").exists() and (directory / "Default/History").exists() and (directory / "Default/Preferences").stat().st_size > 20_000:
        return None  # looks used; the engine explains what is wrong
    for number in range(1, 100):
        target = directory.with_name(f"{directory.name}-unfinished-{number}")
        if not target.exists():
            directory.rename(target)
            directory.mkdir()
            for name in OWN_FILES - {"native-runtime.lock"}:  # sign-ins that were brought and that nobody has used yet
                if (target / name).is_file() and not (target / name).is_symlink():
                    shutil.copyfile(target / name, directory / name)
            return target
    return None


# What the application itself may leave before the first start: a team profile brings the sign-ins of a colleague.
OWN_FILES = {"native-runtime.lock", "camouflow-session.bin", "camouflow-shared.json", "site-storage-to-import.bin"}


def claim_folder(directory: Path) -> bool:
    """Mark a folder with nothing but our own files as a Glint profile; the engine refuses folders that are neither empty nor marked."""
    directory = Path(directory)
    marker = directory / "camouflow-native.json"
    if marker.exists() or not directory.is_dir():
        return False
    names = {path.name for path in directory.iterdir()}
    if not names or not names <= OWN_FILES or any((directory / name).is_symlink() for name in names):
        return False
    marker.write_text(json.dumps({"engine": "camouflow-native", "schema": 1}), encoding="utf-8")
    return True


def _display_dpi() -> int:
    """Of the main display. The value for the whole system stays old until the person signs in to Windows again."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    try:
        user32.MonitorFromPoint.argtypes, user32.MonitorFromPoint.restype = [wintypes.POINT, wintypes.DWORD], wintypes.HMONITOR
        across, down = ctypes.c_uint(), ctypes.c_uint()
        call = ctypes.windll.shcore.GetDpiForMonitor
        call.argtypes = [wintypes.HMONITOR, ctypes.c_int, ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
        if call(user32.MonitorFromPoint(wintypes.POINT(0, 0), 1), 0, ctypes.byref(across), ctypes.byref(down)) == 0 and across.value:
            return across.value
    except (AttributeError, OSError):
        pass
    return user32.GetDpiForSystem() or 96


def host_screen() -> tuple[int, int, int, float]:
    """Width, height, taskbar height and scale of this computer's main screen, as a page sees them."""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        area = wintypes.RECT()
        scale = _display_dpi() / 96
        width, height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0):
            raise OSError("work area is unavailable")
        taskbar = max(0, height - (area.bottom - area.top))
        if width / scale >= 1024 and height / scale >= 600:
            return round(width / scale), round(height / scale), round(taskbar / scale), scale
    except (AttributeError, OSError, ImportError):
        pass
    return 1920, 1080, 40, 1.0


def whole_device_arguments(device: GlintDevice, hidden: bool) -> tuple[str, ...]:
    """The card and the scale of the profile, for a browser that supports them."""
    card = gpu_argument(host_gpu(), device.gpu) if device.gpu else ""
    # A hidden browser gets its scale together with its screen.
    scale = f"--force-device-scale-factor={device.scale / 100:g}" if device.scale and not hidden else ""
    name = "--camouflow-chrome-brand" if device.chrome else ""
    return tuple(argument for argument in (card, scale, name) if argument)


def computer_timezone() -> str:
    from PyQt6.QtCore import QTimeZone

    return bytes(QTimeZone.systemTimeZoneId()).decode("ascii", "ignore")


def accept_languages(locale: str) -> str:
    """The language list desktop Chrome sends for a UI locale, e.g. pl-PL,pl,en-US,en."""
    values = [locale, locale.split("-")[0], "en-US", "en"]
    return ",".join(dict.fromkeys(values))


@dataclass(frozen=True)
class GlintLaunch(NativeConfiguration):
    proxied: bool = False
    behind_computer_proxy: bool = False  # no proxy of its own, but a VPN has written one into Windows
    real_window: bool = False
    hidden: bool = False
    device: GlintDevice | None = None
    screen: tuple[int, int, int, float] | None = None
    extensions: tuple[str, ...] = ()
    extra_arguments: tuple[str, ...] = ()
    hidden_maximized: bool = False
    fonts_can_be_hidden: bool = False
    placed: bool = False  # the person has left the window smaller or moved it: the browser puts it back itself

    def context_options(self, *, admission=None) -> dict:
        options = super().context_options(admission=admission)
        # Playwright would override the language in documents but not in workers, which sites can
        # compare. The command line sets it for the whole browser instead.
        del options["locale"]
        if not options["permissions"]:
            # An empty list means "deny everything" to the driver: sites saw a browser that refuses the
            # camera, location and notifications before asking, and a person could not allow them.
            del options["permissions"]
        if self.real_window:
            # An emulated screen smaller than the browser window is impossible on a real computer.
            for key in _EMULATED_GEOMETRY:
                del options[key]
            options["no_viewport"] = True
        if self.privacy_policy.surface_policy_version != 1:  # that policy brings its own list
            options["ignore_default_args"] = [*CHROMIUM_WITHOUT, *(GLINT_ATTENDED_WITHOUT if GLINT_ATTENDED in self.extra_arguments else ())]
        return options

    def launch_arguments(self, *, admission=None) -> list[str]:
        accept = "--accept-lang=" + self.locale
        arguments = ["--accept-lang=" + accept_languages(self.locale) if argument == accept else argument
                     for argument in super().launch_arguments(admission=admission)]
        arguments.append("--disable-blink-features=AutomationControlled")
        if self.privacy_policy.surface_policy_version != 1:
            arguments += GLINT_WITH
        if self.proxied or self.behind_computer_proxy:
            # Without this, WebRTC reaches STUN servers directly and reveals the real address.
            arguments.append("--webrtc-ip-handling-policy=disable_non_proxied_udp")
        if self.hidden:
            # Glint's own switch removes "HeadlessChrome" from pages, workers and request headers alike.
            arguments.append("--camouflow-native-user-agent")
        if self.real_window and not self.hidden:
            if not self.placed:
                arguments.append("--start-maximized")
        elif self.real_window and self.screen:
            # Without a display Chromium reports an 800x600 screen. The screen is given in physical
            # pixels and divided by its ratio; the window is given as pages see it.
            width, height, taskbar, scale = self.screen
            # A maximized window has no frame, so the page is as wide as in a visible one; a given size would undo it.
            arguments += [*(("--start-maximized",) if self.hidden_maximized else (f"--window-size={width},{height - taskbar}", "--window-position=0,0")),
                          f"--screen-info={{{round(width * scale)}x{round(height * scale)} workAreaBottom={round(taskbar * scale)} devicePixelRatio={scale:g}}}"]
        policy = self.privacy_policy
        if self.device and policy.text_tuning == "native" and policy.font_rasterization == "native":
            arguments += [f"--text-gamma={self.device.text_gamma / 100:g}", f"--text-contrast={self.device.text_contrast / 100:g}"]
        if self.device and not policy.cpu_limit:
            arguments.append(f"--camouflow-hardware-concurrency={self.device.threads}")
        if self.device and not policy.memory_limit:
            arguments.append(f"--camouflow-device-memory={self.device.memory}")
        if self.device and self.device.windows_fonts and self.fonts_can_be_hidden and not policy.fonts:
            from .windows_fonts import argument
            arguments.append(argument())
        if self.extensions:
            folders = ",".join(self.extensions)
            arguments += [f"--disable-extensions-except={folders}", f"--load-extension={folders}"]
        # A page size or DPR of the person is emulated on top of the scale of the display, and 3 became 3.0000001192:
        # no real device says that. Then the profile has no display scale of its own.
        extra = self.extra_arguments if self.real_window else [argument for argument in self.extra_arguments if not argument.startswith("--force-device-scale-factor")]
        return [*arguments, *extra]

    def relevant_mismatches(self, mismatches: list[str]) -> list[str]:
        """Drop window-size differences when the real window was requested instead of an emulated one."""
        if not self.real_window:
            return mismatches
        return [note for note in mismatches if not any(text in note for text in _GEOMETRY_NOTES)]


def window_was_placed(directory: Path) -> bool:
    """Whether the window was closed neither maximized nor too small to be found again."""
    try:
        saved = json.loads((directory / "Default/Preferences").read_text(encoding="utf-8"))["browser"]["window_placement"]
        return saved["maximized"] is False and saved["right"] - saved["left"] >= 400 and saved["bottom"] - saved["top"] >= 300
    except (OSError, ValueError, KeyError, TypeError):
        return False


def usable_settings(settings: dict) -> tuple[dict, bool]:
    """Without the privacy policy of reviewed builds, and whether there was one.

    Only a managed release can carry it out. Any of its switches stopped every profile of the ordinary Glint from opening,
    although each profile has a processor, memory, card and text of its own there already.
    """
    from .native.privacy import NativePrivacyPolicy

    if settings.get("binary_source") == "managed" or not settings.get("privacy_policy"):
        return settings, False
    try:
        needed = bool(NativePrivacyPolicy.from_dict(settings["privacy_policy"]).required_capabilities())
    except (ValueError, TypeError):
        needed = True
    return ({**settings, "privacy_policy": {}}, True) if needed else (settings, False)


def for_launch(configuration: NativeConfiguration, *, proxied: bool, headless: bool,
               proxy_locale: str = "", local_timezone: str = "", device: GlintDevice | None = None,
               screen: tuple[int, int, int, float] | None = None, extensions: tuple[str, ...] = (),
               extra_arguments: tuple[str, ...] = (), hidden_maximized: bool = False, fonts_can_be_hidden: bool = False) -> GlintLaunch:
    """Match an unchanged default environment to the proxy exit and use the real window."""
    values = {field.name: getattr(configuration, field.name) for field in fields(NativeConfiguration)}
    if proxied and proxy_locale and configuration.locale == "en-US":
        values["locale"] = proxy_locale
    if not proxied and device is not None and device.locale and configuration.locale == "en-US":
        values["locale"] = device.locale
    # Also without a proxy: the address of the person and the clock of London do not fit together.
    if local_timezone and configuration.timezone == "UTC":
        values["timezone"] = local_timezone
    real_window = (configuration.environment == "desktop" and configuration.device_scale_factor == 1
                   and (configuration.width, configuration.height) == (1366, 768))
    result = GlintLaunch(**values, proxied=proxied, real_window=real_window, hidden=headless, device=device, screen=screen, extensions=tuple(extensions),
                         extra_arguments=tuple(extra_arguments), hidden_maximized=hidden_maximized, fonts_can_be_hidden=fonts_can_be_hidden)
    result.validate()
    return result
