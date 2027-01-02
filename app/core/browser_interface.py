import asyncio
import json
import locale
import logging
import os
import random
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlsplit

from app.storage import profile_history
from app.core.foreign_settings import clean as clean_foreign
from app.storage.db import (proxy_was_lost,
    DATA_ROOT,
    db_get_camoufox_defaults,
    db_get_cloakbrowser_defaults,
    db_get_native_defaults,
    BROWSER_ENGINES,
    checked_profile_dir_for_email,
    checked_profile_storage,
)

from .driver_names import hide_names
from .browser_launchers import (
    CamoufoxLaunchBuilder,
    CloakBrowserLaunchBuilder,
    load_or_create_cloakbrowser_seed,
    normalize_locale_token,
    split_setting_list,
)
from .browser_lifecycle import BrowserLifecycleManager
from .browser_proxy_service import BrowserProxyService
from .locale_mapping import country_to_locale
from .proxy_utils import LocalHttpProxyServer, LocalSocksProxyServer, parse_proxy
from .page_actions import fill, moves_by_itself, native
from .typing_text import press_keys, type_text


AsyncCamoufox = Any


def _import_camoufox():
    from camoufox import AsyncCamoufox as imported

    return imported


def _ensure_camoufox_browser():
    """Install the tested browser build instead of the newest upstream release."""
    from .camoufox_install import ensure_camoufox

    return ensure_camoufox()


BROWSER_ENGINE_CAMOUFOX = "camoufox"
BROWSER_ENGINE_CLOAKBROWSER = "cloakbrowser"
BROWSER_ENGINE_NATIVE = "native"


def normalize_browser_engine(engine: Optional[str]) -> str:
    normalized = str(engine or "").strip().lower()
    if normalized in BROWSER_ENGINES:
        return normalized
    return BROWSER_ENGINE_CAMOUFOX


def cloakbrowser_profile_dir(profile_dir: Path) -> Path:
    return Path(profile_dir) / BROWSER_ENGINE_CLOAKBROWSER


CAMOUFOX_START_MS = (40_000, 45_000, 180_000)  # the second start can hang, too; the last one is for slow computers
# The graphics process is what fails, mostly when several browsers start together. Pages see the same without it.
WITHOUT_GRAPHICS_PROCESS = {"layers.gpu-process.enabled": False}


class OpeningDeclined(RuntimeError):
    """A person has looked at the address and does not want to open the profile."""


hide_names()


class BrowserInterface:
    """Browser/proxy interface that starts Camoufox or CloakBrowser and exposes a Playwright page."""

    @staticmethod
    def _normalize_locale_token(value: str) -> str:
        return normalize_locale_token(value)

    def __init__(
        self,
        profile_name,
        proxy: str = "",
        keep_browser_open: bool = True,
        camoufox_settings: Optional[Dict[str, object]] = None,
        browser_engine: Optional[str] = None,
        browser_settings: Optional[Dict[str, object]] = None,
        storage_scope: Optional[Dict[str, str]] = None,
        restore_tabs: bool = False,
    ) -> None:
        self.profile_name = profile_name
        self._restore_tabs = bool(restore_tabs)
        self.loop = None  # the event loop this browser lives in, for calls from other threads
        self._session_keeper = None
        self.proxy = proxy
        self._local_profile = storage_scope is None
        self.keep_browser_open = keep_browser_open
        self.profile_root = (checked_profile_storage(self.profile_name, storage_scope)
                             if storage_scope is not None else checked_profile_dir_for_email(self.profile_name))
        self.browser_engine = normalize_browser_engine(browser_engine or "camoufox")
        self.user_data_dir = self.profile_root
        if self.browser_engine == BROWSER_ENGINE_CLOAKBROWSER:
            self.user_data_dir = cloakbrowser_profile_dir(self.profile_root)
        elif self.browser_engine == BROWSER_ENGINE_NATIVE:
            self.user_data_dir = self.profile_root / "native"
        if self.user_data_dir.is_symlink() or self.user_data_dir.is_junction() or not self.user_data_dir.resolve().is_relative_to(self.profile_root.resolve()):
            raise ValueError("Browser directory must not escape its dedicated profile storage")
        os.makedirs(self.user_data_dir, exist_ok=True)
        if self.browser_engine == BROWSER_ENGINE_NATIVE:
            self.user_data_dir = self.user_data_dir.resolve()

        self._browser_settings = browser_settings if browser_settings is not None else (camoufox_settings or {})
        if storage_scope is not None:  # the settings of a team profile were written by others
            own_state = self._browser_settings.get("storage_state_path")  # checked below to lie in the folder of the team
            self._browser_settings = {**clean_foreign(self._browser_settings), **({"storage_state_path": own_state} if own_state else {})}
        self._camoufox_settings = self._browser_settings
        self._camoufox_defaults = db_get_camoufox_defaults()
        self._cloakbrowser_defaults = db_get_cloakbrowser_defaults()
        self._native_defaults = db_get_native_defaults()
        defaults = (self._native_defaults if self.browser_engine == BROWSER_ENGINE_NATIVE else
                    self._cloakbrowser_defaults if self.browser_engine == BROWSER_ENGINE_CLOAKBROWSER else self._camoufox_defaults)
        self._browser_settings = {**defaults, **{key: value for key, value in self._browser_settings.items() if value is not None}}
        if storage_scope is not None and self._browser_settings.get("storage_state_path"):
            state_path = Path(str(self._browser_settings["storage_state_path"]))
            if not state_path.resolve().is_relative_to(self.profile_root.resolve()):
                raise ValueError("Cloud storage state must remain inside its identity-scoped profile directory")
        self._camoufox_settings = self._browser_settings

        self.logger = logging.LoggerAdapter(logging.getLogger(__name__), {"profile": self.profile_name})
        self._proxy_logger = self._init_proxy_logger()

        self.browser = None
        self.context = None
        self.page = None
        self._camoufox_ctx: Optional[AsyncCamoufox] = None
        self._cloakbrowser_context = None
        self._native_runtime = None
        self._native_process_monitor = None
        self._native_resource_error = None
        self._last_native_close_report = None
        self._storage_state_payload: Optional[Dict[str, object]] = None
        self._storage_state_native = False
        self._proxy_config, self._proxy_details = parse_proxy(proxy, profile_name=self.profile_name)
        self._local_proxy: Optional[LocalSocksProxyServer] = None
        self._proxy_service = BrowserProxyService(
            profile_name=self.profile_name,
            proxy_config=self._proxy_config,
            proxy_details=self._proxy_details,
            proxy_logger=self._proxy_logger,
            logger=self.logger,
        )
        self._lifecycle = BrowserLifecycleManager(
            profile_name=self.profile_name,
            user_data_dir_provider=lambda: Path(self.user_data_dir),
            browser_provider=lambda: self.browser,
            context_provider=lambda: self.context,
            page_provider=lambda: self.page,
            logger=self.logger,
            resource_provider=self._native_resource_snapshot if self.browser_engine == BROWSER_ENGINE_NATIVE and os.name == "nt" else None,
        )

        if proxy and not self._proxy_config:
            msg = f"Proxy string provided for {self.profile_name} failed to parse; browser launch will be blocked"
            self.logger.warning(msg)
            self._proxy_logger.warning(msg)

    def _init_proxy_logger(self) -> logging.LoggerAdapter:
        proxy_logger = logging.getLogger("proxy_log")
        if not proxy_logger.handlers:
            proxy_logger.setLevel(logging.INFO)
            log_path = DATA_ROOT / "logs" / "proxy.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(log_path, encoding="utf-8")
            from app.utils.gui_logging import PROFILE_FILTER, ProfileFormatter

            fmt = ProfileFormatter("%(asctime)s %(levelname)s [%(profile)s] %(message)s")
            handler.setFormatter(fmt)
            handler.addFilter(PROFILE_FILTER)
            proxy_logger.addHandler(handler)
        proxy_logger.propagate = True
        return logging.LoggerAdapter(proxy_logger, {"profile": self.profile_name})

    def _build_launch_kwargs(self) -> Dict[str, object]:
        builder = CamoufoxLaunchBuilder(
            profile_name=self.profile_name,
            user_data_dir=Path(self.user_data_dir),
            browser_settings=self._camoufox_settings,
            defaults=self._camoufox_defaults,
            proxy_config=self._proxy_config,
            proxy_details=self._proxy_details,
            proxy_service=self._proxy_service,
            proxy_logger=self._proxy_logger,
            logger=self.logger,
            detect_browser_locale=self._detect_browser_locale,
        )
        try:
            return builder.build()
        finally:
            if builder.local_proxy:
                self._local_proxy = builder.local_proxy
                self._proxy_service.set_local_proxy(self._local_proxy)

    def _build_cloakbrowser_launch_kwargs(self) -> Dict[str, object]:
        proxy_config = self._prepare_chromium_proxy()
        builder = CloakBrowserLaunchBuilder(
            profile_root=Path(self.profile_root),
            defaults=self._cloakbrowser_defaults,
            browser_settings=self._browser_settings,
            proxy_config=proxy_config,
            detect_browser_locale=self._detect_browser_locale,
            detect_browser_timezone=self._detect_browser_timezone,
        )
        return builder.build()

    def _prepare_chromium_proxy(self):
        proxy_config = self._proxy_config
        if self._proxy_details and self._proxy_details.scheme.startswith("socks"):
            self._local_proxy = LocalHttpProxyServer(self._proxy_details, profile_name=self.profile_name)
            proxy_config = {"server": self._local_proxy.start()}
        return proxy_config

    @staticmethod
    def _context_kwargs_from_settings(settings: Dict[str, object]) -> Dict[str, object]:
        kwargs: Dict[str, object] = {}
        headers = settings.get("extra_http_headers")
        if isinstance(headers, dict) and headers:
            kwargs["extra_http_headers"] = {str(k): str(v) for k, v in headers.items() if str(k).strip()}
        permissions = split_setting_list(settings.get("permissions"))
        if permissions:
            kwargs["permissions"] = permissions
        storage_state_path = str(settings.get("storage_state_path") or "").strip()
        if storage_state_path:
            kwargs["storage_state"] = storage_state_path
        for key in ("ignore_https_errors", "java_script_enabled", "bypass_csp", "accept_downloads"):
            if key in settings:
                kwargs[key] = bool(settings.get(key))
        return kwargs

    async def _apply_context_runtime_settings(self) -> None:
        if not self.context:
            return
        headers = self._browser_settings.get("extra_http_headers")
        if isinstance(headers, dict) and headers:
            try:
                await self.context.set_extra_http_headers({str(k): str(v) for k, v in headers.items() if str(k).strip()})
            except Exception:
                self.logger.warning("Cannot apply extra HTTP headers for %s", self.profile_name, exc_info=True)
        permissions = split_setting_list(self._browser_settings.get("permissions"))
        if permissions:
            try:
                await self.context.grant_permissions(permissions)
            except Exception:
                self.logger.warning("Cannot grant browser permissions for %s", self.profile_name, exc_info=True)

    def _load_storage_state_payload(self) -> Optional[Dict[str, object]]:
        """Read and validate the storage state file before the browser launches.

        Failing here (no browser started yet) is better than failing after launch.
        """
        defaults = (self._native_defaults if self.browser_engine == BROWSER_ENGINE_NATIVE else
                    self._cloakbrowser_defaults if self.browser_engine == BROWSER_ENGINE_CLOAKBROWSER else self._camoufox_defaults)
        settings = dict(defaults or {})
        settings.update({key: value for key, value in self._browser_settings.items() if value is not None})
        path = str(settings.get("storage_state_path") or "").strip()
        if not path:
            return None
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise RuntimeError(f"Cannot read storage state for {self.profile_name}: {exc}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError(f"Storage state for {self.profile_name} must be a JSON object")
        for key in ("cookies", "origins"):
            entries = payload.get(key, [])
            if not isinstance(entries, list) or any(not isinstance(item, dict) for item in entries):
                raise RuntimeError(f"Storage state {key} for {self.profile_name} must be a list of objects")
        for origin in payload.get("origins", []):
            entries = origin.get("localStorage", [])
            if (
                not isinstance(origin.get("origin"), str)
                or not isinstance(entries, list)
                or any(
                    not isinstance(item, dict)
                    or not isinstance(item.get("name"), str)
                    or not isinstance(item.get("value"), str)
                    for item in entries
                )
            ):
                raise RuntimeError(f"Invalid storage state origin for {self.profile_name}")
            try:
                url = urlsplit(origin["origin"])
                valid_origin = (
                    url.scheme in {"http", "https"} and url.hostname
                    and url.path in {"", "/"} and not url.query and not url.fragment
                    and url.username is None and url.password is None
                )
            except ValueError:
                valid_origin = False
            if not valid_origin:
                raise RuntimeError(f"Invalid storage state origin URL for {self.profile_name}")
        return payload

    async def _restore_storage_state(self) -> None:
        """Restore cookies/localStorage once, before the browser is ready."""
        if not self.context or not self._storage_state_payload or self._storage_state_native:
            return
        payload = self._storage_state_payload
        from .session_snapshot import import_needed, mark_imported

        # A persistent profile keeps what was imported. Importing on every start would
        # overwrite newer cookies with the old file.
        digest = import_needed(Path(self.user_data_dir), lambda: json.dumps(payload, sort_keys=True).encode("utf-8"))
        if digest is None:
            return
        cookies = payload.get("cookies")
        if isinstance(cookies, list) and cookies:
            try:
                await self.context.add_cookies(cookies)
            except Exception as exc:
                raise RuntimeError(f"Cannot restore storage state cookies for {self.profile_name}") from exc
        origins = payload.get("origins")
        if isinstance(origins, list) and origins:
            restore_page = None
            try:
                restore_page = await self.context.new_page()
                await restore_page.route(
                    "**/*", lambda route: route.fulfill(status=200, content_type="text/html", body="")
                )
                for origin in origins:
                    if not origin.get("localStorage"):
                        continue
                    await restore_page.goto(origin["origin"], wait_until="domcontentloaded", timeout=30000)
                    await restore_page.evaluate(
                        "items => { for (const item of items) localStorage.setItem(item.name, item.value); }",
                        origin["localStorage"],
                    )
            except Exception as exc:
                raise RuntimeError(f"Cannot restore storage state localStorage for {self.profile_name}") from exc
            finally:
                if restore_page is not None:
                    await restore_page.close()
        mark_imported(Path(self.user_data_dir), digest)

    async def _take_site_storage(self) -> None:
        """What sites kept in the previous browser of this profile, once. It must not block the launch."""
        if not self.context or self.browser_engine != "native":
            return
        from . import site_storage

        place = self.profile_root, Path(self.user_data_dir)
        try:
            if not await asyncio.to_thread(site_storage.waits, *place):
                return
            await site_storage.apply(place[1], self.context, self.logger)
        except Exception:
            self.logger.warning("Cannot bring the storage of sites to %s", self.profile_name, exc_info=True)

        async def later() -> None:
            await asyncio.sleep(site_storage.KEEP_SECONDS)
            await self._forget_site_storage()
        self._site_storage_given = asyncio.create_task(later())

    async def _forget_site_storage(self) -> None:
        from . import site_storage

        self._site_storage_given = None
        try:
            await asyncio.to_thread(site_storage.forget, self.profile_root, Path(self.user_data_dir))
        except OSError:
            self.logger.warning("The storage of sites that was brought to %s is still there", self.profile_name)

    async def _take_waiting_cookies(self) -> None:
        """Cookies brought from another browser, once. A bad file must not block the launch."""
        if not self.context:
            return
        from .waiting_cookies import apply

        try:
            added = await apply(self.profile_root, self.context, self.logger)
            if added:
                self.logger.info("Imported %s cookies into %s", added, self.profile_name)
        except Exception:
            self.logger.warning("Cannot import the waiting cookies of %s", self.profile_name, exc_info=True)

    async def _restore_session_cookies(self) -> None:
        """Bring back cookies the browser dropped on exit; a failure must not block the launch."""
        self._session_keeper = None
        if not self.context or self._storage_state_native or not self._browser_settings.get("persistent_context", True):
            return
        from .session_snapshot import SessionKeeper

        keeper = SessionKeeper(Path(self.user_data_dir), self.logger, self._restore_tabs)
        try:
            restored = await keeper.restore_cookies(self.context)
            if restored:
                self.logger.info("Restored %s cookies for %s", restored, self.profile_name)
        except Exception:
            self.logger.warning("Cannot restore the saved session for %s", self.profile_name, exc_info=True)
        self._session_keeper = keeper

    def _probe_proxy_endpoint(self) -> bool:
        return self._proxy_service.probe_endpoint()

    def _verify_proxy_connection(self) -> bool:
        return self._proxy_service.verify_connection()

    def _detect_proxy_locale(self) -> Optional[str]:
        return self._proxy_service.detect_locale()

    async def _human_type(self, element, text: str, clear: bool = True) -> None:
        """Type text into an element character by character with small random delays."""
        if element is None:
            return
        if self.browser_engine == BROWSER_ENGINE_NATIVE and hasattr(element, "page"):
            # Glint has no humanized mode to turn on. Text without a single key press is noticeable; a long one looks pasted.
            if clear:
                await type_text(element, text, (0.03, 0.11), 400)
            else:
                await native(element).focus()
                if len(text) > 400:
                    await native(element.page).keyboard.insert_text(text)
                else:
                    await press_keys(element.page, text, (0.03, 0.11))
            return
        humanize_raw = self._browser_settings.get("humanize", True)
        humanize_enabled = (
            humanize_raw
            if isinstance(humanize_raw, bool)
            else str(humanize_raw).lower() not in {"0", "false", "no", "off"}
        )
        if not humanize_enabled:
            if clear:
                await fill(element, text)
            else:
                await native(element).type(text)
            return
        if self.browser_engine == BROWSER_ENGINE_CLOAKBROWSER and humanize_enabled:
            if not self.page.viewport_size:
                raise RuntimeError("CloakBrowser humanization requires a fixed viewport. Set both window width and height in the profile/browser settings, or explicitly disable humanization.")
        if clear and hasattr(element, "page"):
            await type_text(element, text)
            return
        if hasattr(element, "page"):
            await native(element).focus()
            await press_keys(element.page, text, (0.05, 0.25))
            return
        if clear:
            try:
                await element.fill("")
            except Exception:
                pass
        for ch in text:
            await element.type(ch)
            await asyncio.sleep(random.uniform(0.05, 0.25))

    def _geo_proxy_context(self):
        return self._proxy_service.geo_proxy_context()

    def _current_proxy_host_label(self) -> Optional[str]:
        return self._proxy_service.current_host_label()

    def _fetch_country_via_proxy(self, timeout: int = 10) -> dict:
        return self._proxy_service.fetch_country(timeout=timeout)

    @staticmethod
    def _country_to_locale(country: str) -> str:
        return country_to_locale(country)

    def _detect_browser_locale(self) -> str:
        """
        Detect locale for the browser using a public geo IP API. Priority:
        1) proxy geo lookup; 2) OS locale; 3) en-US.
        """
        proxy_locale = self._detect_proxy_locale()
        if proxy_locale:
            return proxy_locale

        os_locale, _ = locale.getdefaultlocale()
        if os_locale:
            return os_locale
        return "en-US"

    @staticmethod
    def _timezone_from_geo_data(geo_data: Optional[dict]) -> Optional[str]:
        return BrowserProxyService.timezone_from_geo_data(geo_data)

    def _detect_browser_timezone(self) -> Optional[str]:
        return self._proxy_service.detect_timezone()

    # Set before start() to let scripts on this computer join the browser. Chromium engines only.
    allow_automation = False
    automation_url = ""
    ready = False

    def _automation_arguments(self) -> list[str]:
        """The application keeps its private pipe; the port is an additional way in."""
        if not self.allow_automation:
            return []
        Path(self.user_data_dir, "DevToolsActivePort").unlink(missing_ok=True)
        return ["--remote-debugging-port=0"]

    def _read_automation_url(self) -> str:
        if not self.allow_automation or self.browser_engine == BROWSER_ENGINE_CAMOUFOX:
            return ""
        try:
            port, path = Path(self.user_data_dir, "DevToolsActivePort").read_text(encoding="ascii").splitlines()[:2]
            return f"ws://127.0.0.1:{int(port)}{path}"
        except (OSError, ValueError):
            self.logger.warning("The browser of %s did not report its automation address", self.profile_name)
            return ""

    async def start(self):
        self.loop = asyncio.get_running_loop()
        self.ready, self.automation_url = False, ""
        self._last_native_close_report = None
        self._lifecycle.reset_for_start()
        self._storage_state_payload = self._load_storage_state_payload()
        self._storage_state_native = False
        if self.proxy and not self._proxy_config:
            msg = f"Proxy configured for {self.profile_name} but failed to parse; browser launch aborted."
            self.logger.error(msg)
            self._proxy_logger.error(msg)
            raise RuntimeError("Proxy parse failed; see logs/proxy.log for details.")
        if not self.proxy and self._local_profile and proxy_was_lost(self.profile_name):
            raise RuntimeError("The proxy of this profile was lost in a failure. Set it in the settings of the profile. If it had none, press Save there without a proxy. Not opened, so that sites do not see your own address")

        if self._proxy_config:
            if not self._verify_proxy_connection():
                raise RuntimeError(f"Proxy verification failed: {self._proxy_service.failure}")
            self._proxy_config = getattr(self._proxy_service, "proxy_config", self._proxy_config)  # what the proxy really is
            self._proxy_details = getattr(self._proxy_service, "proxy_details", self._proxy_details)
            if not self._detect_proxy_locale():
                msg = f"Proxy locale detection failed for {self.profile_name}; browser launch aborted."
                self.logger.error(msg)
                self._proxy_logger.error(msg)
                raise RuntimeError("Proxy locale detection failed; see logs/proxy.log for details.")

        if self.before_opening is not None and not self._proxy_config:
            try:  # the time zone needs the same answer a moment later, so it is not asked twice
                await asyncio.wait_for(asyncio.to_thread(self._proxy_service.fetch_country, 4), 5)
            except asyncio.TimeoutError:
                pass
        if self.before_opening is not None and not await self.before_opening(self._proxy_service.address_seen()):
            raise OpeningDeclined("You chose not to open it")
        if self.person_present and self.bookmarks:
            from .shared_bookmarks import add
            await asyncio.to_thread(add, self.browser_engine, Path(self.user_data_dir), Path(self.profile_root), self.bookmarks)
        if self.browser_engine in (BROWSER_ENGINE_CLOAKBROWSER, BROWSER_ENGINE_NATIVE):
            from .chromium_leftovers import sweep
            await asyncio.to_thread(sweep, Path(self.user_data_dir))
        try:
            if self.browser_engine == BROWSER_ENGINE_CLOAKBROWSER:
                await self._start_cloakbrowser()
            elif self.browser_engine == BROWSER_ENGINE_NATIVE:
                await self._start_native()
            else:
                self._lifecycle.starting = True
                try:
                    await self._start_camoufox()
                finally:
                    self._lifecycle.starting = False
            await self._restore_storage_state()
            await self._restore_session_cookies()
            await self._take_waiting_cookies()
            await self._take_site_storage()
        except BaseException:
            await self.close(force=True)
            raise
        if getattr(self.context, "pages", None) and self.context.pages:
            self.page = self.context.pages[0]
        else:
            self.page = await self.context.new_page()
        if self.browser_engine == BROWSER_ENGINE_CAMOUFOX:
            from .ordinary_defaults import CAMOUFOX_SCRIPT
            await self.context.add_init_script(CAMOUFOX_SCRIPT)  # before any site is opened
            if str(self._browser_settings.get("humanize", True)).lower() not in {"0", "false", "no", "off"}:
                moves_by_itself(self.context)
        elif self.browser_engine == BROWSER_ENGINE_CLOAKBROWSER and self.person_present:  # a scenario does not type into the address bar
            from .cloak_search import choose
            await choose(self.context, Path(self.user_data_dir))
        await self._apply_context_runtime_settings()
        self._attach_close_listeners()
        self._keep_downloads()
        self._leave_dialogs_to_person()
        if self._lifecycle.has_process_exit_callbacks():
            self._start_process_watchdog()
        self.logger.info("%s context started for %s", self.browser_engine, self.profile_name)
        self.page.set_default_navigation_timeout(60000)
        self.page.set_default_timeout(60000)
        if self._session_keeper is not None:
            if self.person_present:
                self._session_keeper.start_pages = self.start_pages
            await self._session_keeper.start(self.context, self.page)
        await self._greet()
        self.automation_url = self._read_automation_url()
        self._opened_at = time.monotonic()
        profile_history.write(self.profile_root, "open", engine=self.browser_engine, by="person" if self.person_present else "program",
                              exit=getattr(self, "exit_changed_to", "") or self._proxy_service.address_seen(), proxy=bool(self._proxy_config))
        self.ready = True
        self._notify_browser_ready()

    # Set before start when a person works in the window and nothing else answers for them.
    person_present = False
    # Asked when the address is known and nothing has been opened yet; False stops the start.
    before_opening: Optional[Callable] = None
    _opened_at: Optional[float] = None
    bookmarks: list = []
    start_pages: list = []  # opened only for a person: a scenario begins with one clean tab
    greeting: dict = {}  # words for the empty first tab, in the language of the person

    async def _greet(self) -> None:
        if not self.person_present or not self.greeting or getattr(self._session_keeper, "opened_tabs", 0):
            return
        from .first_tab import show
        try:
            await asyncio.wait_for(show(self.page, self.profile_name, {"native": "Glint", "cloakbrowser": "CloakBrowser"}.get(self.browser_engine, "Camoufox"),
                                        bool(self._proxy_config), self._proxy_service.address_seen() or "", self.greeting), timeout=5)
        except Exception as error:  # the browser is open and works without it
            self.logger.info("The first tab stayed empty: %s", type(error).__name__)

    def _leave_dialogs_to_person(self) -> None:
        """Without a listener the driver cancels every question of a site ("Delete?") at once, before anybody sees it."""
        if self.person_present:
            self.context.on("dialog", lambda _dialog: None)

    # Told about files that were downloaded: a path, or the reason why a file was not kept.
    on_file_saved: Optional[Callable[[Path], None]] = None
    on_file_lost: Optional[Callable[[str], None]] = None

    def _keep_downloads(self) -> None:
        from .downloads import DownloadKeeper

        self._downloads = DownloadKeeper(self.profile_name, self.logger, lambda path: self.on_file_saved and self.on_file_saved(path),
                                         lambda text: self.on_file_lost and self.on_file_lost(text))
        try:
            self._downloads.start(self.context)
        except Exception:
            self.logger.warning("Downloads of %s will not be kept", self.profile_name, exc_info=True)

    preparing_engine = False

    async def _prepare_engine(self, work) -> None:
        """The first launch downloads a browser. Until that is done, stopping the profile is immediate."""
        from .engine_download import in_background

        self.preparing_engine = True
        try:
            await in_background(work)
        finally:
            self.preparing_engine = False

    async def _start_camoufox(self) -> None:
        await self._prepare_engine(_ensure_camoufox_browser)
        from .camoufox_search import enable_installed
        await asyncio.to_thread(enable_installed)
        from .ublock_cache import shrink
        await asyncio.to_thread(shrink, Path(self.user_data_dir))
        launch_kwargs = self._build_launch_kwargs()
        self.logger.info("Launching Camoufox for %s with kwargs keys: %s", self.profile_name, sorted(launch_kwargs))
        Camoufox = _import_camoufox()
        from .camoufox_options import finalize, forget_switches

        use_persistent = launch_kwargs.get("persistent_context", False)
        if use_persistent:
            try:
                await asyncio.to_thread(forget_switches, Path(self.user_data_dir), launch_kwargs)
            except OSError:
                self.logger.warning("Old switches of %s were not removed", self.profile_name, exc_info=True)
        # Firefox asks "Open in Troubleshoot Mode?" when Shift is down while it starts, and waits for an answer
        # instead of opening: a capital letter typed at that moment stopped every profile that was being opened.
        os.environ["MOZ_DISABLE_SAFE_MODE_KEY"] = "1"
        if use_persistent and not launch_kwargs.get("fonts"):
            spoken = await self._camoufox_language(Camoufox, finalize, launch_kwargs)
            if spoken:
                launch_kwargs = {**launch_kwargs, "firefox_user_prefs": {**(launch_kwargs.get("firefox_user_prefs") or {}), **spoken}}
        # Rarely Firefox starts without a window and never recovers (its GPU process fails). A new start helps.
        for limit in CAMOUFOX_START_MS:
            attempt = {**launch_kwargs, "timeout": limit}
            if limit != CAMOUFOX_START_MS[0]:
                attempt["firefox_user_prefs"] = {**WITHOUT_GRAPHICS_PROCESS, **(launch_kwargs.get("firefox_user_prefs") or {})}
            self._camoufox_ctx = Camoufox(**await asyncio.to_thread(finalize, attempt))
            try:
                camoufox_result = await self._camoufox_ctx.__aenter__()
                break
            except Exception as error:
                if limit == CAMOUFOX_START_MS[-1] or type(error).__name__ != "TimeoutError":
                    raise
                self.logger.warning("Camoufox did not start in time for %s, trying once more", self.profile_name)
                context, self._camoufox_ctx = self._camoufox_ctx, None
                try:
                    await context.__aexit__(None, None, None)
                except Exception:
                    self.logger.debug("The failed start was not cleaned up completely", exc_info=True)
        if use_persistent:
            self.context = camoufox_result
            self.browser = getattr(self.context, "browser", None)
        else:
            self.browser = camoufox_result
            settings = dict(self._camoufox_defaults)
            settings.update({key: value for key, value in self._browser_settings.items() if value is not None})
            context_kwargs = self._context_kwargs_from_settings(settings)
            if self._storage_state_payload is not None:
                context_kwargs["storage_state"] = self._storage_state_payload
            self.context = await self.browser.new_context(**context_kwargs)
            # new_context applies storage_state natively; skip the manual restore.
            self._storage_state_native = True

    async def _camoufox_language(self, camoufox, finalize, launch_kwargs) -> dict:
        from .camoufox_language import prepare

        async def hidden_start(preferences: dict) -> None:
            given = {**launch_kwargs, "headless": True, "timeout": CAMOUFOX_START_MS[-1],
                     "firefox_user_prefs": {**(launch_kwargs.get("firefox_user_prefs") or {}), **preferences}}
            async with camoufox(**await asyncio.to_thread(finalize, given)):
                await asyncio.sleep(1)  # the pack is registered right after the start

        try:
            from camoufox.pkgman import launch_path

            executable = str(launch_path())
        except Exception:
            return {}
        locale = launch_kwargs.get("locale")
        return await prepare(Path(self.user_data_dir), executable, str(locale[0] if isinstance(locale, (list, tuple)) and locale else locale or ""), hidden_start)

    async def _start_cloakbrowser(self) -> None:
        from .extensions import bring_data

        try:
            await asyncio.to_thread(bring_data, Path(self.user_data_dir))
        except OSError:
            self.logger.warning("Data of extensions was not brought for %s", self.profile_name, exc_info=True)
        try:
            from cloakbrowser import launch_context_async, launch_persistent_context_async
            from .ordinary_defaults import ordinary_cloakbrowser
            ordinary_cloakbrowser()
        except Exception as exc:
            from app.utils.missing_files import advice
            raise RuntimeError(advice("CloakBrowser is not installed. Run: pip install -r requirements.txt")) from exc
        from .engine_download import prepare_cloakbrowser

        await self._prepare_engine(prepare_cloakbrowser)

        merged = dict(self._cloakbrowser_defaults or {})
        merged.update({k: v for k, v in (self._browser_settings or {}).items() if v is not None})
        launch_kwargs = self._build_cloakbrowser_launch_kwargs()
        use_persistent = bool(merged.get("persistent_context", True))
        self.logger.info(
            "Launching CloakBrowser for %s with kwargs keys: %s",
            self.profile_name,
            sorted(launch_kwargs),
        )
        try:
            context_kwargs = launch_kwargs.pop("context_kwargs", {})
            if not isinstance(context_kwargs, dict):
                context_kwargs = {}
            # Persistent contexts require manual restoration after launch.
            context_kwargs.pop("storage_state", None)
            if use_persistent:
                persistent_kwargs = dict(launch_kwargs)
                persistent_kwargs["args"] = [*(persistent_kwargs.get("args") or []), *self._automation_arguments()]
                persistent_kwargs.update(context_kwargs)
                from .cloak_search import offer_passwords
                await asyncio.to_thread(offer_passwords, Path(self.user_data_dir))
                self.context = await launch_persistent_context_async(str(self.user_data_dir), **persistent_kwargs)
                self._cloakbrowser_context = self.context
                self.browser = getattr(self.context, "browser", None)
            else:
                if self._storage_state_payload is not None:
                    context_kwargs["storage_state"] = self._storage_state_payload
                self.context = await launch_context_async(**launch_kwargs, **context_kwargs)
                self._cloakbrowser_context = self.context
                self.browser = getattr(self.context, "browser", None)
                self._storage_state_native = True
        except Exception as exc:
            self.logger.exception("CloakBrowser start failed for %s", self.profile_name)
            raise RuntimeError(f"CloakBrowser start failed: {exc}") from exc

    async def _start_native(self) -> None:
        from .glint_device import scaled_screen
        from .dead_proxy import set_in_windows
        from .glint_launch import claim_folder, computer_timezone, for_launch, host_screen, profile_device, set_aside_unfinished, usable_settings, whole_device_arguments, window_was_placed
        from .native.configuration import NativeConfiguration
        from .extensions import enabled_paths
        from .glint_install import resolve_executable, supports_chrome_name, supports_hidden_maximized, supports_whole_device, supports_windows_fonts
        from .native.runtime import NativeRuntime
        from . import site_storage
        from .extensions import bring_data

        if self._native_runtime is not None and self._native_runtime.has_resources:
            raise RuntimeError("Previous Native runtime has not finished closing")
        usable, dropped = usable_settings(self._browser_settings)
        if dropped:
            self.logger.warning("The Glint privacy settings of %s need a managed release and are not used", self.profile_name)
        configuration = NativeConfiguration.from_settings(usable)
        from .engine_download import prepare_glint
        try:
            await self._prepare_engine(lambda: prepare_glint(dict(self._browser_settings)))
            executable = await asyncio.to_thread(resolve_executable, dict(self._browser_settings))
        except ValueError as error:
            raise RuntimeError(str(error)) from error
        if self._native_runtime is not None and self._native_runtime.has_resources:
            raise RuntimeError("Previous Native runtime has not finished closing")
        headless = self._browser_settings.get("headless", False)
        if not isinstance(headless, bool):
            raise ValueError("Native headless setting must be a boolean")
        monitor = self._native_process_monitor
        if monitor is not None:
            await monitor.close()
            if self._native_process_monitor is monitor:
                self._native_process_monitor = None
        if self._native_runtime is not None and self._native_runtime.has_resources:
            raise RuntimeError("Previous Native runtime has not finished closing")
        self._native_resource_error = None
        proxied = self._proxy_config is not None
        locale, timezone = "", ""
        if proxied:
            locale = await asyncio.to_thread(self._detect_proxy_locale) or ""
            timezone = await asyncio.to_thread(self._detect_browser_timezone) or ""
        elif configuration.timezone == "UTC":
            # By the address, not by the clock of the computer: a VPN of the whole system changes the address only.
            try:
                timezone = await asyncio.wait_for(asyncio.to_thread(self._detect_browser_timezone), 6) or ""
            except asyncio.TimeoutError:
                self.logger.warning("The time zone of %s was not learned in time; the one of the computer is used", self.profile_name)
            timezone = timezone or computer_timezone()
        from .ordinary_defaults import GLINT_ATTENDED, GLINT_UNATTENDED
        from .settings_rescue import mend
        whole = await asyncio.to_thread(supports_whole_device, executable)
        device = await asyncio.to_thread(profile_device, self.profile_root, None, whole, supports_chrome_name(executable), supports_windows_fonts(executable))
        configuration = for_launch(configuration, proxied=proxied, headless=headless, proxy_locale=locale, local_timezone=timezone,
                                   device=device,
                                   screen=scaled_screen(host_screen(), device.scale if whole else 0) if headless else None,
                                   hidden_maximized=supports_hidden_maximized(executable), fonts_can_be_hidden=supports_windows_fonts(executable),
                                   extensions=tuple(await asyncio.to_thread(enabled_paths, "native", self._browser_settings.get("extension_choice"), proxied)),
                                   extra_arguments=(*(whole_device_arguments(device, headless) if whole else ()), (GLINT_ATTENDED if self.person_present else GLINT_UNATTENDED),
                                                    *self._automation_arguments()))
        if not proxied and await asyncio.to_thread(set_in_windows):
            configuration = replace(configuration, behind_computer_proxy=True)
        if self.person_present and await asyncio.to_thread(window_was_placed, Path(self.user_data_dir)):
            configuration = replace(configuration, placed=True)
        proxy = self._prepare_chromium_proxy()
        for attempt in (1, 2):
            await self._forget_unfinished_start(set_aside_unfinished)
            await asyncio.to_thread(claim_folder, Path(self.user_data_dir))
            try:
                await asyncio.to_thread(site_storage.place, self.profile_root, Path(self.user_data_dir))
                await asyncio.to_thread(bring_data, Path(self.user_data_dir))
            except OSError:
                self.logger.warning("The storage of sites was not placed for %s", self.profile_name, exc_info=True)
            try:
                damaged = await asyncio.to_thread(mend, Path(self.user_data_dir))
                if damaged:
                    self.logger.warning("Settings of the browser were damaged for %s and came back from the copy: %s", self.profile_name, ", ".join(damaged))
            except OSError:
                self.logger.warning("Settings of the browser were not looked at for %s", self.profile_name, exc_info=True)
            if self.person_present and self.bookmarks:
                from .native.profile_version import windows_binary_version
                from .shared_bookmarks import add_before_first_start
                try:
                    await asyncio.to_thread(lambda: add_before_first_start(Path(self.user_data_dir), Path(self.profile_root), self.bookmarks, windows_binary_version(executable)))
                except (OSError, ValueError):
                    self.logger.warning("Shared bookmarks were not added for %s", self.profile_name, exc_info=True)
            self._native_runtime = NativeRuntime(Path(self.user_data_dir), executable, configuration)
            try:
                self.context = await self._native_runtime.start(headless=headless, proxy=proxy)
                break
            except Exception as error:
                # The first start reads hundreds of megabytes: on a busy hard disk it can take too long once.
                if attempt == 2 or type(error).__name__ != "TimeoutError" or self._native_runtime.has_resources:
                    raise
                self.logger.warning("Glint did not start in time for %s, trying once more", self.profile_name)
        self.browser = self.context.browser

        if os.name == "nt":
            from .native.process_monitor import BrowserProcessMonitor
            try:
                self._native_process_monitor = await BrowserProcessMonitor.bind(self.context)
            except Exception as error:
                self._native_resource_error = type(error).__name__
                self.logger.warning("Glint process-tree telemetry unavailable for %s", self.profile_name, exc_info=True)

    async def _forget_unfinished_start(self, set_aside) -> None:
        for remaining in range(20, -1, -1):
            try:
                moved = await asyncio.to_thread(set_aside, Path(self.user_data_dir))
                break
            except OSError:
                # The stopped browser may still be letting its files go.
                if not remaining:
                    self.logger.warning("An unfinished Glint start could not be moved away for %s", self.profile_name)
                    return
                await asyncio.sleep(0.5)
        if moved is not None:
            self.logger.warning("The first start of Glint for %s had not finished; its data was moved to %s", self.profile_name, moved.name)

    def _native_resource_snapshot(self) -> Dict[str, Any]:
        monitor = self._native_process_monitor
        if monitor is None:
            if self._native_resource_error is not None:
                return {"state": "unavailable", "error_type": self._native_resource_error}
            return {"state": "warming"}
        try:
            return {"state": "ready", **monitor.sample()}
        except (OSError, ValueError, RuntimeError) as error:
            return {"state": "unavailable", "error_type": type(error).__name__}

    def _start_process_watchdog(self) -> None:
        self._lifecycle.start_process_watchdog()

    TEARDOWN_TIMEOUT_SECONDS = 8.0

    async def _teardown_browser(self) -> None:
        if self._native_runtime is not None:
            await self._native_runtime.close()
            return
        if self.context:
            await self.context.close()
        elif self.page:
            await self.page.close()

    @property
    def native_close_report(self) -> Optional[Dict[str, Any]]:
        report = getattr(self, "_last_native_close_report", None)
        if report is None:
            return None
        runtime = self._native_runtime
        return {**report, "resources_retained": (runtime is not None and runtime.has_resources)
                or self._native_process_monitor is not None}

    async def close(self, force: bool = False):
        close_started = time.monotonic()
        native_report = None
        if self.browser_engine == BROWSER_ENGINE_NATIVE:
            if (getattr(self, "_last_native_close_report", None) is None or self.browser or self.context
                    or (self._native_runtime is not None and self._native_runtime.has_resources)
                    or self._native_process_monitor is not None):
                self._last_native_close_report = {"complete": False, "kept_open": False, "forced": False,
                                                  "teardown_error": None, "cleanup_error": None,
                                                  "telemetry_cleanup_error": None,
                                                  "elapsed_seconds": None}
            native_report = self._last_native_close_report
        if self.keep_browser_open and (self.browser or self.context) and not force:
            if native_report is not None:
                native_report["kept_open"] = True
            self.logger.info(
                "Keeping %s session for %s open; force close when finished.",
                self.browser_engine,
                self.profile_name,
            )
            return

        self.logger.info("Closing %s resources for %s", self.browser_engine, self.profile_name)
        if self._opened_at is not None:
            opened, self._opened_at = self._opened_at, None
            profile_history.write(self.profile_root, "close", seconds=int(time.monotonic() - opened))
        downloads, self._downloads = getattr(self, "_downloads", None), None
        if downloads is not None:
            await downloads.finish()
        keeper = getattr(self, "_session_keeper", None)
        if keeper is not None:
            self._session_keeper = None
            try:
                await asyncio.wait_for(keeper.finish(), 15)
            except asyncio.TimeoutError:  # the snapshot from a moment ago stays
                self.logger.warning("The browser of %s did not tell its tabs and cookies before closing", self.profile_name)
        teardown_timeout = (self._native_runtime.CLOSE_TIMEOUT_SECONDS if self._native_runtime is not None
                            else self.TEARDOWN_TIMEOUT_SECONDS)
        telemetry_cancelled = None
        try:
            given, self._site_storage_given = getattr(self, "_site_storage_given", None), None
            if given is not None:
                given.cancel()
            await asyncio.wait_for(self._teardown_browser(), timeout=teardown_timeout)
            if given is not None:
                from .site_storage import closed_in_order

                if await asyncio.to_thread(closed_in_order, Path(self.user_data_dir)):
                    await self._forget_site_storage()
        except asyncio.TimeoutError:
            if native_report is not None:
                native_report.update(forced=True, teardown_error="timeout")
            # Firefox persistent contexts occasionally hang in teardown until
            # Playwright's internal ~30s timeout; kill the process tree instead.
            self.logger.warning(
                "Browser teardown timed out for %s (budget %ss); killing browser processes",
                self.profile_name,
                teardown_timeout,
            )
            await asyncio.to_thread(self._lifecycle.kill_profile_processes)
        except asyncio.CancelledError:
            if native_report is not None:
                native_report["teardown_error"] = "cancelled"
            raise
        except Exception as error:
            if native_report is not None:
                native_report["teardown_error"] = type(error).__name__
            self.logger.warning(
                "Browser teardown failed for %s", self.profile_name, exc_info=True
            )
        finally:
            if self._native_process_monitor is not None:
                try:
                    await self._native_process_monitor.close()
                except asyncio.CancelledError as error:
                    telemetry_cancelled = error
                    if native_report is not None:
                        native_report["telemetry_cleanup_error"] = "cancelled"
                except Exception as error:
                    if native_report is not None:
                        native_report["telemetry_cleanup_error"] = type(error).__name__
                    self.logger.warning("Glint telemetry cleanup failed for %s", self.profile_name, exc_info=True)
                else:
                    self._native_process_monitor = None
            if self._native_runtime is not None:
                try:
                    await self._native_runtime.close()
                except asyncio.CancelledError:
                    if native_report is not None:
                        native_report["cleanup_error"] = "cancelled"
                    raise
                except Exception as error:
                    if native_report is not None:
                        native_report["cleanup_error"] = type(error).__name__
                    self.logger.warning("Native driver cleanup failed for %s", self.profile_name, exc_info=True)
                else:
                    self._native_runtime = None
            if self._camoufox_ctx:
                try:
                    await asyncio.wait_for(
                        self._camoufox_ctx.__aexit__(None, None, None),
                        timeout=self.TEARDOWN_TIMEOUT_SECONDS,
                    )
                except Exception:
                    self.logger.warning(
                        "Camoufox context exit failed for %s", self.profile_name, exc_info=True
                    )
                    await asyncio.to_thread(self._lifecycle.kill_profile_processes)
                self._camoufox_ctx = None
            if self.browser_engine == BROWSER_ENGINE_CLOAKBROWSER and self.browser:
                try:
                    await asyncio.wait_for(self.browser.close(), timeout=self.TEARDOWN_TIMEOUT_SECONDS)
                except Exception:
                    self.logger.warning("Browser close failed for %s", self.profile_name, exc_info=True)
                    await asyncio.to_thread(self._lifecycle.kill_profile_processes)
            if self._local_proxy:
                self._local_proxy.stop()
                self._local_proxy = None
                self._proxy_service.set_local_proxy(None)
            self.browser = None
            self.context = None
            self.page = None
            self._notify_process_exited()
            self._notify_browser_closed()
            self._lifecycle.reset_ready()
            if native_report is not None:
                native_report["complete"] = True
                if native_report["elapsed_seconds"] is None:
                    native_report["elapsed_seconds"] = round(time.monotonic() - close_started, 3)
        if telemetry_cancelled is not None:
            raise telemetry_cancelled

    def add_process_exit_callback(self, callback: Callable[[], None]) -> None:
        self._lifecycle.add_process_exit_callback(callback)

    def add_close_callback(self, callback: Callable[[], None]) -> None:
        self._lifecycle.add_close_callback(callback)

    def add_resource_callback(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        self._lifecycle.add_resource_callback(callback)

    def add_ready_callback(self, callback: Callable[[], None]) -> None:
        self._lifecycle.add_ready_callback(callback)

    def _notify_browser_closed(self) -> None:
        self._lifecycle.notify_browser_closed()

    def _notify_process_exited(self) -> None:
        self._lifecycle.notify_process_exited()

    def _notify_browser_ready(self) -> None:
        self._lifecycle.notify_browser_ready()

    def _attach_close_listeners(self) -> None:
        self._lifecycle.attach_close_listeners()
