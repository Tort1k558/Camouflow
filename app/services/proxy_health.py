from __future__ import annotations

import base64
import ipaddress
import json
import re
import socket
import ssl
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

from app.core.https_proxy import usable
from app.core.proxy_utils import parse_proxy

PROXY_INTERNET_CHECK_URL = "https://ipwho.is/"
# Asked when the first one has answered but refused: many people share the address of a proxy, and its free limit ends.
MORE_CHECK_URLS = ("http://ip-api.com/json/?fields=status,message,country,regionName,city,timezone,query,isp,hosting", "https://ipinfo.io/json")


def network_kind(payload: Dict[str, object]) -> Tuple[str, str]:
    """Whose address sites see: "hosting" for a data center, "isp" for a home or mobile one, or nothing when it is not told.

    The services do not tell a mobile address from a home one reliably, so neither do we.
    """
    connection = payload.get("connection")
    connection = connection if isinstance(connection, dict) else {}
    kind = str(connection.get("type") or "").lower()
    if isinstance(payload.get("hosting"), bool):  # ip-api.com
        kind = "hosting" if payload["hosting"] else "isp"
    owner = connection.get("isp") or payload.get("isp") or ""
    return kind if kind in ("hosting", "isp") else "", str(owner)[:80] if isinstance(owner, str) else ""


def probe_proxy_endpoint(proxy_value: str, timeout_s: float = 5.0) -> Tuple[bool, Optional[int], str, Dict[str, object]]:
    """Does the proxy reach the internet, and where does it come out?

    A service that has answered with a refusal proves that the proxy works, so another one is asked.
    When the proxy itself fails, there is nothing more to ask.

    Returns: (ok, latency_ms, error_text, meta).
    """
    first = None
    for check_url in (PROXY_INTERNET_CHECK_URL, *MORE_CHECK_URLS):
        result = _probe(proxy_value, timeout_s, check_url)
        first = first or result
        if result[0]:
            return result
        if result[3].get("http_status") in (None, 407):
            break
    return first


def _probe(proxy_value: str, timeout_s: float, check_url: str) -> Tuple[bool, Optional[int], str, Dict[str, object]]:
    """
    Checks that the proxy can actually reach the internet by querying one geo-IP JSON endpoint.

    Returns: (ok, latency_ms, error_text, meta).
    """

    def _recv_until(sock_obj: socket.socket, marker: bytes, limit: int) -> bytes:
        buf = b""
        while marker not in buf and len(buf) < limit:
            chunk = sock_obj.recv(8192)
            if not chunk:
                break
            buf += chunk
        return buf

    def _read_http_response(sock_obj: socket.socket, headers_only: bool = False) -> Tuple[Optional[int], Dict[str, str], bytes, str]:
        head = _recv_until(sock_obj, b"\r\n\r\n", 256 * 1024)
        if b"\r\n\r\n" not in head:
            return None, {}, b"", "invalid response headers"
        header_raw, remainder = head.split(b"\r\n\r\n", 1)
        if len(header_raw) > 256 * 1024:
            return None, {}, b"", "HTTP response headers exceed size limit"
        lines = header_raw.split(b"\r\n")
        if not lines:
            return None, {}, b"", "empty response"
        first = lines[0].decode("iso-8859-1", errors="replace").strip()
        match = re.match(r"^HTTP/\d\.\d\s+(\d{3})\b", first)
        if not match:
            return None, {}, b"", f"invalid response: {first[:120]}"
        status = int(match.group(1))
        headers: Dict[str, str] = {}
        for raw_line in lines[1:]:
            line = raw_line.decode("iso-8859-1", errors="replace")
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

        if headers_only:
            return status, headers, b"", ""
        body = b""
        if "content-length" in headers and "transfer-encoding" in headers:
            return status, headers, b"", "conflicting HTTP response framing"
        if "content-length" in headers:
            try:
                need = int(headers["content-length"])
            except ValueError:
                return status, headers, b"", "invalid HTTP content length"
            if not 0 <= need <= 2 * 1024 * 1024:
                return status, headers, b"", "HTTP content length exceeds response limit"
            if need >= 0:
                body = remainder
                while len(body) < need and len(body) < 2 * 1024 * 1024:
                    chunk = sock_obj.recv(min(8192, need - len(body)))
                    if not chunk:
                        break
                    body += chunk
                body = body[:need]
                if len(body) != need:
                    return status, headers, b"", "truncated HTTP response body"
                return status, headers, body, ""

        # Transfer-Encoding: chunked
        if headers.get("transfer-encoding", "").lower() == "chunked":
            data = remainder
            out = b""
            while len(out) <= 2 * 1024 * 1024:
                # Ensure we have a full chunk-size line
                while b"\r\n" not in data and len(data) < 256 * 1024:
                    chunk = sock_obj.recv(8192)
                    if not chunk:
                        break
                    data += chunk
                if b"\r\n" not in data:
                    break
                size_line, data = data.split(b"\r\n", 1)
                size_str = size_line.split(b";", 1)[0].decode("ascii", errors="replace").strip()
                try:
                    size = int(size_str, 16)
                except ValueError:
                    return status, headers, b"", "invalid HTTP chunk size"
                if size < 0 or size > 2 * 1024 * 1024 - len(out):
                    return status, headers, b"", "HTTP chunk exceeds response limit"
                if size == 0:
                    while not (data.startswith(b"\r\n") or b"\r\n\r\n" in data) and len(data) < 256 * 1024:
                        chunk = sock_obj.recv(8192)
                        if not chunk:
                            break
                        data += chunk
                    if not (data.startswith(b"\r\n") or b"\r\n\r\n" in data):
                        return status, headers, b"", "truncated HTTP chunk trailer"
                    return status, headers, out, ""
                while len(data) < size + 2 and len(data) < 2 * 1024 * 1024:
                    chunk = sock_obj.recv(8192)
                    if not chunk:
                        break
                    data += chunk
                if len(data) < size + 2:
                    return status, headers, b"", "truncated HTTP chunk body"
                if data[size:size + 2] != b"\r\n":
                    return status, headers, b"", "invalid HTTP chunk ending"
                out += data[:size]
                data = data[size + 2 :]  # skip data + CRLF
            return status, headers, b"", "incomplete HTTP chunked response"
        if "transfer-encoding" in headers:
            return status, headers, b"", "unsupported HTTP transfer encoding"

        # Fallback: read until close (bounded).
        body = remainder
        while len(body) <= 2 * 1024 * 1024:
            chunk = sock_obj.recv(min(8192, 2 * 1024 * 1024 + 1 - len(body)))
            if not chunk:
                break
            body += chunk
        if len(body) > 2 * 1024 * 1024:
            return status, headers, b"", "HTTP response exceeds size limit"
        return status, headers, body, ""

    def _json_ok(payload: Dict[str, object]) -> bool:
        # ipwho.is -> {"success": true, ...}
        if isinstance(payload.get("success"), bool):
            return bool(payload.get("success"))
        # ip-api -> {"status":"success", ...}
        status = payload.get("status")
        if isinstance(status, str):
            return status.lower() == "success"
        # ipinfo.io -> no word about success, an error object instead
        return "error" not in payload and bool(payload.get("ip")) and bool(payload.get("country"))

    def _open_tls(sock_obj: socket.socket, server_hostname: str) -> ssl.SSLSocket:
        ctx = ssl.create_default_context()
        return ctx.wrap_socket(sock_obj, server_hostname=server_hostname)

    def _proxy_connect_http(
        proxy_host: str,
        proxy_port: int,
        target_host: str,
        target_port: int,
        user: str,
        password: str,
    ) -> Tuple[Optional[socket.socket], str]:
        try:
            sock_obj = socket.create_connection((proxy_host, proxy_port), timeout=timeout_s)
            sock_obj.settimeout(timeout_s)
        except OSError as exc:
            return None, str(exc)

        auth_line = ""
        if user:
            token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
            auth_line = f"Proxy-Authorization: Basic {token}\r\n"
        req = (
            f"CONNECT {target_host}:{target_port} HTTP/1.1\r\n"
            f"Host: {target_host}:{target_port}\r\n"
            f"{auth_line}"
            "Connection: close\r\n"
            "\r\n"
        )
        try:
            sock_obj.sendall(req.encode("iso-8859-1", errors="replace"))
            status, _, _, err = _read_http_response(sock_obj, headers_only=True)
        except OSError as exc:
            try:
                sock_obj.close()
            except Exception:
                pass
            return None, str(exc)
        if status != 200:
            try:
                sock_obj.close()
            except Exception:
                pass
            return None, err or (f"connect failed (http status {status})" if status else "connect failed")
        return sock_obj, ""

    raw = str(proxy_value or "").strip()
    if not raw:
        return False, None, "empty proxy value", {"mode": "internet", "target": check_url}

    _, details = parse_proxy(raw)
    if details is None:
        return False, None, "invalid proxy format", {"mode": "internet", "target": check_url}
    try:
        details = usable(details)
    except OSError as error:
        return False, None, str(error), {"mode": "internet", "target": check_url}
    scheme, host, port = details.scheme, details.host, details.port
    user, password = details.username or "", details.password or ""

    parsed = urlparse(check_url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return False, None, f"unsupported check url: {check_url}", {"mode": "internet", "target": check_url}
    target_host = parsed.hostname
    target_port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    target_path = parsed.path or "/"
    if parsed.query:
        target_path += "?" + parsed.query

    start = time.perf_counter()
    sock_obj = None
    try:
        meta: Dict[str, object] = {"mode": "internet", "target": check_url}
        scheme_l = (scheme or "socks5").lower()
        if scheme_l.startswith("socks"):
            try:
                import socks  # type: ignore
            except Exception as exc:
                ms = int((time.perf_counter() - start) * 1000)
                return False, ms, f"missing PySocks dependency: {exc}", meta
            proxy_type = socks.SOCKS5 if "5" in scheme_l else socks.SOCKS4
            sock_obj = socks.create_connection(
                (target_host, target_port), timeout=timeout_s,
                proxy_type=proxy_type, proxy_addr=host, proxy_port=port, proxy_rdns=True,
                proxy_username=user or None, proxy_password=password or None,
            )
            if parsed.scheme.lower() == "https":
                sock_obj = _open_tls(sock_obj, target_host)
            request_target = target_path
        elif scheme_l in {"http", "https"}:
            if parsed.scheme.lower() == "https":
                sock_obj, err = _proxy_connect_http(host, port, target_host, target_port, user, password)
                if not sock_obj:
                    ms = int((time.perf_counter() - start) * 1000)
                    return False, ms, err or "CONNECT failed", meta
                sock_obj = _open_tls(sock_obj, target_host)
                request_target = target_path
            else:
                sock_obj = socket.create_connection((host, port), timeout=timeout_s)
                sock_obj.settimeout(timeout_s)
                request_target = check_url
        else:
            ms = int((time.perf_counter() - start) * 1000)
            return False, ms, f"unsupported proxy scheme: {scheme_l}", meta

        headers = [
            f"Host: {target_host}",
            "User-Agent: AlmazProxyCheck/1.0",
            "Accept: application/json",
            "Connection: close",
        ]
        if user and scheme_l in {"http", "https"} and parsed.scheme.lower() == "http":
            token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
            headers.append(f"Proxy-Authorization: Basic {token}")
        req = "GET " + request_target + " HTTP/1.1\r\n" + "\r\n".join(headers) + "\r\n\r\n"
        sock_obj.sendall(req.encode("iso-8859-1", errors="replace"))
        status, _, body, status_err = _read_http_response(sock_obj)
        ms = int((time.perf_counter() - start) * 1000)
        if status is None or status_err:
            return False, ms, status_err, meta
        meta["http_status"] = int(status)
        if not (200 <= status < 300):
            return False, ms, f"http status {status}", meta
        try:
            payload = json.loads(body.decode("utf-8", errors="replace") or "{}")
        except Exception as exc:
            return False, ms, f"invalid json: {exc}", meta
        if not isinstance(payload, dict):
            return False, ms, "geo response must be a JSON object", meta
        if not _json_ok(payload):
            msg = payload.get("message") if isinstance(payload.get("message"), str) else payload.get("error")
            return False, ms, str(msg or "geo lookup failed"), meta

        ip = payload.get("ip") or payload.get("query")
        try:
            if not isinstance(ip, str):
                raise ValueError("missing IP")
            ipaddress.ip_address(ip)
        except ValueError:
            return False, ms, "geo response has no valid IP address", meta

        if isinstance(payload, dict):
            country = payload.get("country")
            code = str(payload.get("country_code") or payload.get("countryCode") or country or "").upper()
            if len(code) == 2 and code.isascii() and code.isalpha():
                meta["country_code"] = code
            city = payload.get("city")
            timezone = payload.get("timezone")
            if isinstance(timezone, dict):
                timezone = timezone.get("id") or timezone.get("name")
            region = payload.get("region") or payload.get("regionName")
            if isinstance(ip, str) and ip:
                meta["ip"] = ip
            meta["network"], meta["owner"] = network_kind(payload)
            if isinstance(country, str) and country:
                meta["country"] = country
            if isinstance(region, str) and region:
                meta["region"] = region
            if isinstance(city, str) and city:
                meta["city"] = city
            if isinstance(timezone, str) and timezone:
                meta["timezone"] = timezone
        return True, ms, "", meta
    except OSError as exc:
        ms = int((time.perf_counter() - start) * 1000)
        return (
            False,
            ms,
            str(exc),
            {"mode": "internet", "target": check_url},
        )
    finally:
        if sock_obj is not None:
            sock_obj.close()

