"""What a technical error of a browser means and what to do about it.

Only for showing: logs and the details of a run keep the whole text of the browser.
The examples in tests/real_browser_errors.json were collected from Glint, Camoufox and CloakBrowser.
"""

from __future__ import annotations

import re

_TECHNICAL = re.compile(r"net::ERR_|NS_ERROR_|SSL_ERROR_|SEC_ERROR_|Timeout [\d.]+ms exceeded|strict mode violation|browser has been closed|Proxy Authentication Required")
_KIND = re.compile(r"^(timeout|selector_changed|proxy_failure|bot_check|browser_crash|playwright_error|action_error): ")
_CODES = (
    (r"ERR_PROXY_AUTH\w*|NS_ERROR_PROXY_AUTHENTICATION_FAILED|Proxy Authentication Required", "The proxy did not accept the login or password"),
    (r"ERR_PROXY_CONNECTION_FAILED|ERR_SOCKS_CONNECTION\w*|ERR_TUNNEL_CONNECTION_FAILED|NS_ERROR_PROXY_CONNECTION_REFUSED|NS_ERROR_UNKNOWN_PROXY_HOST|NS_ERROR_PROXY_\w+",
     "The proxy does not answer or did not accept the login. Check it on the page Proxies"),
    (r"ERR_HTTP_RESPONSE_CODE_FAILURE", "The site or the proxy answered with an error. Check the login and password of the proxy"),
    (r"ERR_INTERNET_DISCONNECTED|NS_ERROR_OFFLINE", "There is no internet connection"),
    (r"ERR_BLOCKED_BY_CLIENT", "The browser did not open the site: it has no HTTPS and waits for your answer, or an extension blocks it. {}"),
    (r"ERR_NAME_NOT_RESOLVED|NS_ERROR_UNKNOWN_HOST", "The site was not found: {}"),
    (r"ERR_CERT_\w+|ERR_SSL_\w+|SSL_ERROR_\w+|SEC_ERROR_\w+|NS_ERROR_NET_INADEQUATE_SECURITY", "The secure connection to the site failed: {}"),
    (r"ERR_CONNECTION_\w+|ERR_EMPTY_RESPONSE|ERR_TIMED_OUT|ERR_ADDRESS_UNREACHABLE|NS_ERROR_CONNECTION_REFUSED|NS_ERROR_NET_\w+", "The site does not answer: {}"),
    (r"browser has been closed", "The browser was closed before the work was finished"),
)
_STATES = {"intercepts pointer events": "Something on the page covers the element: {}", "element is not visible": "The element is on the page but not visible: {}",
           "locator resolved to hidden": "The element is on the page but not visible: {}", "element is not enabled": "The site keeps the element disabled: {}"}


def _address(text: str) -> str:
    found = re.search(r"\bat (https?://\S+)", text) or re.search(r'navigating to "([^"]+)"', text)
    return re.sub(r"^https?://", "", found[1]).split("/")[0][:80] if found else ""


def _element(text: str) -> str:
    found = re.search(r"waiting for (?!element|navigation)(.+?)(?: to be \w+)?\s*$", text, re.M)
    if not found:
        return ""
    inside = re.fullmatch(r'locator\((["\'])(.*)\1\)(?:\.first|\.nth\(\d+\))?', found[1])
    return (inside[2] if inside else found[1])[:120]


def _with(sentence: str, value: str) -> str:
    return sentence.format(value) if value else sentence.removesuffix(": {}")


def explain(text: str) -> str:
    """Plain words for a known technical error; any other text comes back unchanged."""
    step = re.match(r"Step \d+: ", text)
    start = step[0] if step else ""
    body = text[len(start):]
    if " (artifacts: " in body:  # the folder with the screenshot has its own button
        body = re.sub(r"\s*\(artifacts: .*\)\s*\Z", "", body, flags=re.S)
    body = _KIND.sub("", body)
    if _TECHNICAL.search(body):
        body = _meaning(body) or body
    if "\nCall log:" in body:  # unknown: at least one line, not the whole protocol
        body = re.sub(r"^\w+\.\w+: ", "", body.partition("\nCall log:")[0].split("\n")[0])
    return start + body


def _meaning(text: str) -> str:
    for codes, sentence in _CODES:
        if re.search(codes, text):
            return _with(sentence, _address(text)) if "{}" in sentence else sentence
    unknown = re.search(r"net::(ERR_\w+)|(NS_ERROR_\w+)", text)
    if unknown:
        return f"The page could not be opened ({unknown[1] or unknown[2]})"
    several = re.search(r"strict mode violation: (.+?) resolved to (\d+) elements", text)
    if several:
        inside = re.fullmatch(r'locator\((["\'])(.*)\1\)', several[1])
        return f"{several[2]} elements fit, choose a more exact one: {(inside[2] if inside else several[1])[:120]}"
    limit = re.search(r"Timeout ([\d.]+)ms exceeded", text)
    if not limit:
        return ""
    seconds = f"{float(limit[1].rstrip('.')) / 1000:g}"
    if "navigating to" in text:
        return _with(f"The page did not open in {seconds} seconds: {{}}", _address(text))
    last = max(_STATES, key=text.rfind)  # what the browser saw at the end of the waiting
    if last in text:
        return _with(_STATES[last], _element(text))
    if "waiting for navigation" in text:
        return f"The page did not change in {seconds} seconds"
    if "locator resolved to" not in text and _element(text):
        return f"The element was not found in {seconds} seconds: {_element(text)}"
    return f"The page did not react in {seconds} seconds"
