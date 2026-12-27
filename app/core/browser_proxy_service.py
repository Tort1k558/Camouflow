import base64
import http.client
import json
import socket
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from functools import partial
from typing import Dict, Optional

import socks

from .https_proxy import usable
from .proxy_failure import reason
from .locale_mapping import country_to_locale
from .proxy_utils import LocalSocksProxyServer, ProxyDetails


class _SocksHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, proxy: ProxyDetails, **kwargs):
        self._proxy = proxy
        super().__init__(*args, **kwargs)

    def connect(self):
        self.sock = socks.create_connection(
            (self.host, self.port), timeout=self.timeout, source_address=self.source_address,
            proxy_type=socks.SOCKS4 if "4" in self._proxy.scheme else socks.SOCKS5,
            proxy_addr=self._proxy.host, proxy_port=self._proxy.port, proxy_rdns=True,
            proxy_username=self._proxy.username, proxy_password=self._proxy.password,
            socket_options=((socket.IPPROTO_TCP, socket.TCP_NODELAY, 1),),
        )


class _SocksHTTPSConnection(_SocksHTTPConnection, http.client.HTTPSConnection):
    def connect(self):
        super().connect()
        try:
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)
        except BaseException:
            self.sock.close()
            raise


class _ProfileProxyHandler(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
    def __init__(self, proxy: ProxyDetails):
        urllib.request.HTTPSHandler.__init__(self)
        self._proxy = proxy

    def _prepare_http(self, request):
        if self._proxy.scheme != "http":
            raise urllib.error.URLError("TLS-to-proxy lookups are not supported; no plaintext fallback")
        host = f"[{self._proxy.host}]" if ":" in self._proxy.host else self._proxy.host
        if self._proxy.username:
            auth = base64.b64encode(f"{self._proxy.username}:{self._proxy.password or ''}".encode("utf-8")).decode("ascii")
            request.add_unredirected_header("Proxy-Authorization", "Basic " + auth)
        request.set_proxy(f"{host}:{self._proxy.port}", "http")

    def http_open(self, request):
        if self._proxy.scheme.startswith("socks"):
            return self.do_open(partial(_SocksHTTPConnection, proxy=self._proxy), request)
        self._prepare_http(request)
        return urllib.request.HTTPHandler.http_open(self, request)

    def https_open(self, request):
        if self._proxy.scheme.startswith("socks"):
            return self.do_open(partial(_SocksHTTPSConnection, proxy=self._proxy), request, context=self._context)
        self._prepare_http(request)
        return urllib.request.HTTPSHandler.https_open(self, request)


class BrowserProxyService:
    """Proxy verification and geo detection for a browser profile."""

    def __init__(
        self,
        profile_name: str,
        proxy_config: Optional[Dict[str, str]],
        proxy_details: Optional[ProxyDetails],
        proxy_logger,
        logger,
    ) -> None:
        self.profile_name = profile_name
        self.proxy_config = proxy_config
        self.proxy_details = proxy_details
        self.proxy_logger = proxy_logger
        self.logger = logger
        self.local_proxy: Optional[LocalSocksProxyServer] = None
        self.failure = ""  # why the last verification failed, for the person
        self._place: Optional[tuple] = None

    def set_local_proxy(self, local_proxy: Optional[LocalSocksProxyServer]) -> None:
        self.local_proxy = local_proxy

    def prepare(self) -> None:
        """Replace what was written by what the proxy really is; raises OSError when nobody answers there."""
        found = usable(self.proxy_details) if self.proxy_details and self.proxy_config else self.proxy_details
        if found is not self.proxy_details:
            self.proxy_details = found
            host = f"[{self.proxy_details.host}]" if ":" in self.proxy_details.host else self.proxy_details.host
            self.proxy_config = {**self.proxy_config, "server": f"{found.scheme}://{host}:{found.port}"}

    def current_host_label(self) -> Optional[str]:
        """Return the active proxy host:port (respecting local bridge) for logging."""
        if not self.proxy_details or not self.proxy_details.host:
            return None
        proxy_host = self.proxy_details.host
        proxy_port = self.proxy_details.port
        if self.local_proxy and self.local_proxy.port:
            proxy_host = "127.0.0.1"
            proxy_port = self.local_proxy.port
        return f"{proxy_host}:{proxy_port}"

    def probe_endpoint(self) -> bool:
        """Quick TCP probe to avoid long browser waits when the proxy is unreachable."""
        if not self.proxy_details:
            return True
        try:
            with socket.create_connection((self.proxy_details.host, int(self.proxy_details.port)), timeout=8):
                return True
        except Exception as exc:
            self.failure = reason(str(exc))
            self.proxy_logger.error(
                "Proxy TCP probe failed for %s: %s:%s - %s",
                self.profile_name,
                self.proxy_details.host,
                self.proxy_details.port,
                exc,
            )
            return False

    def verify_connection(self) -> bool:
        """Verify that configured proxy is reachable and resolves to a country."""
        if not self.proxy_config:
            return True
        if not self.proxy_details:
            self.proxy_logger.error("Proxy verification failed for %s: missing parsed details.", self.profile_name)
            return False

        host_label = f"{self.proxy_details.host}:{self.proxy_details.port}"
        try:
            self.prepare()
        except OSError as error:
            self.failure = reason(str(error))
            self.proxy_logger.error("Proxy verification failed for %s (%s): %s", self.profile_name, host_label, error)
            return False
        if not self.probe_endpoint():
            self.proxy_logger.error("Proxy verification failed for %s (unreachable %s).", self.profile_name, host_label)
            return False

        geo_response = self.fetch_country()
        if geo_response and geo_response.get("country_code"):
            self.proxy_logger.info(
                "Proxy verification succeeded for %s (%s -> %s).",
                self.profile_name,
                host_label,
                geo_response.get("country_code"),
            )
            return True

        self.failure = reason(str((geo_response or {}).get("error") or "")) or "The services that tell its country did not answer"
        self.proxy_logger.error(
            "Proxy verification failed for %s (%s). Details: %s",
            self.profile_name,
            host_label,
            geo_response,
        )
        return False

    def detect_locale(self) -> Optional[str]:
        """Detect locale strictly via the configured proxy."""
        if not self.proxy_config:
            return None
        host_label = self.current_host_label()
        if not host_label:
            return None
        data = self.fetch_country()
        if data and data.get("country_code"):
            locale_str = country_to_locale(data.get("country_code"))
            self.proxy_logger.info("Locale detected via proxy %s -> %s", host_label, locale_str)
            return locale_str
        self.proxy_logger.error("Locale not detected via proxy %s; payload: %s", host_label, data)
        return None

    def detect_timezone(self) -> Optional[str]:
        """Detect timezone id via geo IP lookup."""
        geo_data = self.fetch_country()
        timezone_id = self.timezone_from_geo_data(geo_data)
        host_label = self.current_host_label()
        if timezone_id:
            if host_label:
                self.proxy_logger.info("Timezone detected via proxy %s -> %s", host_label, timezone_id)
            else:
                self.logger.info("Timezone detected via geo lookup -> %s", timezone_id)
            return timezone_id

        if host_label:
            self.proxy_logger.error("Timezone not detected via proxy %s; payload: %s", host_label, geo_data)
        else:
            self.logger.warning("Timezone lookup failed via geo API: %s", geo_data)
        return None

    @staticmethod
    def timezone_from_geo_data(geo_data: Optional[dict]) -> Optional[str]:
        """Extract timezone identifier from geo API payload."""
        if not isinstance(geo_data, dict):
            return None
        timezone_info = geo_data.get("timezone")
        if isinstance(timezone_info, dict):
            for key in ("id", "name", "tz"):
                tz_candidate = timezone_info.get(key)
                if tz_candidate:
                    return tz_candidate
            tz_candidate = timezone_info.get("utc")
            if tz_candidate:
                return tz_candidate
        elif isinstance(timezone_info, str) and timezone_info:
            return timezone_info

        for fallback_key in ("timezone_id", "time_zone"):
            tz_candidate = geo_data.get(fallback_key)
            if isinstance(tz_candidate, str) and tz_candidate:
                return tz_candidate
        return None

    PLACE_SECONDS = 60

    def exit_seen(self) -> str:
        """Where sites see the browser, as it was learned at the start through its own proxy; empty when it was not."""
        return self.address_seen() if self.proxy_details else ""

    def address_seen(self) -> str:
        """The same for a profile without a proxy, too: then it is the address of this computer and must not leave it."""
        if not self._place:
            return ""
        found = self._place[1]
        address = found.get("ip") or found.get("query")
        return " · ".join(part for part in (str(found.get("country_code") or ""), address if isinstance(address, str) else "") if part)

    def fetch_country(self, timeout: int = 10) -> dict:
        """The country of the address. One launch asks three times, for the check, the language and the time zone:
        one answer is quicker, and a rotating proxy cannot give three different countries."""
        if self._place and time.monotonic() - self._place[0] < self.PLACE_SECONDS:
            return dict(self._place[1])
        found = self._ask_country(timeout)
        if found.get("country_code"):
            self._place = (time.monotonic(), dict(found))
        return found

    def _ask_country(self, timeout: int = 10) -> dict:
        """Try multiple public geo APIs (over the current proxy) to get country code."""

        def _open_with_proxy(opener, url: str):
            if opener:
                with opener.open(url, timeout=timeout) as resp:
                    return json.load(resp)
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                return json.load(resp)

        # A service may answer politely that its limit has ended: only an answer with a country counts.
        services = (
            ("https://ipwho.is/", "country_code"),
            ("http://ip-api.com/json/?fields=countryCode,status,message,timezone,query,isp,hosting", "countryCode"),
            ("https://ipinfo.io/json", "country"),
        )
        last_error, silent = "", 0
        with self.geo_proxy_context() as opener:
            for url, field in services:
                try:
                    data = _open_with_proxy(opener, url)
                    code = str(data.get(field) or "") if isinstance(data, dict) else ""
                    if len(code) == 2 and code.isalpha():
                        return {**data, "success": True, "country_code": code.upper()}
                    last_error = last_error or str(data.get("message") or data.get("error") or "") if isinstance(data, dict) else last_error
                except Exception as exc:
                    last_error = str(exc)
                    why = reason(last_error)
                    if why == "No answer in time":
                        silent += 1
                        timeout = min(timeout, 4)  # the next service will hardly be luckier through a silent proxy
                    if silent == 2 or why in ("Wrong login or password", "Access refused: check login and payment", "The proxy is not paid") or opener and why in ("Address not found", "Connection refused"):
                        break
        return {"success": False, "error": last_error or "unknown"}

    @contextmanager
    def geo_proxy_context(self):
        """Wrap geo IP requests so they always go through the current proxy."""
        if not self.proxy_details or not self.proxy_details.host:
            yield None
            return

        proxy_host = self.proxy_details.host
        proxy_port = int(self.proxy_details.port)
        if self.local_proxy and self.local_proxy.port:
            proxy_host = "127.0.0.1"
            proxy_port = int(self.local_proxy.port)

        details = ProxyDetails(
            scheme=(self.proxy_details.scheme or "").lower(), host=proxy_host, port=proxy_port,
            username=self.proxy_details.username, password=self.proxy_details.password,
        )
        yield urllib.request.build_opener(urllib.request.ProxyHandler({}), _ProfileProxyHandler(details))
