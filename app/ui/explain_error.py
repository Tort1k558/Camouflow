"""What a technical error of a browser means and what to do about it.

Only for showing: logs and the details of a run keep the whole text of the browser.
The examples in tests/real_browser_errors.json were collected from Glint, Camoufox and CloakBrowser.
"""

from __future__ import annotations

import re

_TECHNICAL = re.compile(r"net::ERR_|NS_ERROR_|SSL_ERROR_|SEC_ERROR_|Timeout [\d.]+ms exceeded|strict mode violation|browser has been closed|Proxy Authentication Required|Cannot navigate to invalid URL|Invalid url\b|Invalid timezone ID")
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
    (r"Cannot navigate to invalid URL|Invalid url\b", "This is not an address of a site. Write it like example.com"),
    (r"launch\w*: Target page, context or browser has been closed", "The browser closed right at its start. An antivirus can do this: look into its quarantine. If it is not that, install the browser again on the page Browser engines"),
    (r"Invalid timezone ID", "Browsers do not know the time zone of this profile. Open its settings and write a large city there, for example Moscow"),
    (r"browser has been closed", "The browser was closed before the work was finished"),
)
# Refusals of Windows: the number, then the words of the system, then the path.
_SYSTEM = re.compile(r"(?P<start>(?:[^\[\n]{1,200}: )?)\[(?:Errno|WinError) (\d+)\] [^\n]*?(?:: (?P<quote>['\"])(?P<path>.+?)(?P=quote)(?: -> .*)?)?\Z")
_REFUSALS = {("2", "3"): "The file or folder is not there any more: {}", ("5", "13", "32"): "Windows does not let the program use this: {}. Close the program that has it open, or choose another folder",
             ("28", "112"): "There is no space left on the disk", ("17", "183"): "There is a file with this name already: {}"}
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


# Refusals of the engine, which speaks of itself as Native.
_GLINT = {
    'Native viewport dimensions must be integers between 240 and 8192':
        'The width and height of the page must be whole numbers from 240 to 8192. Empty fields mean automatic',
    'Native device scale factor must be between 0.5 and 4':
        'DPR must be a number from 0.5 to 4, for example 1.25. An empty field means automatic',
    'Native locale must be a BCP47 language tag':
        'Write the language like en-US, pl-PL or ru. An empty field means automatic',
    'Native timezone must be a valid IANA timezone':
        'There is no such time zone. Write it like Europe/Warsaw. An empty field means automatic',
    'Unsupported Native browser permission':
        'Glint does not know this permission. Known are, for example, geolocation, notifications, camera and microphone',
    'Native HTTP headers must be an object':
        'Headers must be written as JSON, for example {"X-Name": "value"}',
    'Native identity headers must not override the browser configuration':
        'These headers tell sites which browser it is, and Glint sets them itself. Remove them',
    'Native Chromium executable must be an installed absolute file':
        'Your own Glint build was not found. Clear the field My own build in Browser engines, and the installed Glint will be used',
    'Configure an absolute Native binary store path':
        'Managed release is chosen, but its folder is not. In Browser engines choose Installed or my own build',
    'No managed Native binary is active':
        'There is no active release in this folder. In Browser engines choose Installed or my own build',
    'Expected a lowercase SHA-256 release checksum':
        'The checksum must have 64 digits and small letters a–f',
    'Native archive checksum mismatch':
        'The archive differs from its checksum. Download it again',
    'Insufficient disk space to stage Native archive':
        'There is not enough space on the disk to unpack Glint',
    'Insufficient disk space to unpack Native archive':
        'There is not enough space on the disk to unpack Glint',
    'Another process is updating Native binaries':
        'Another CamouFlow is installing Glint into this folder. Wait a minute',
}


# Our own short sentences that need more words.
_STEPS = {
    "Duplicate account identifier":
        "There is a profile with this name already. Choose another one",
    "Element not found for click":
        "The button or link of this step is not on the page. The site may have changed. Open the step and show it again with the mouse",
    "Element not found for typing":
        "The field of this step is not on the page. The site may have changed. Open the step and show it again with the mouse",
    "Element not found for selection":
        "The list of this step is not on the page. The site may have changed. Open the step and show it again with the mouse",
    "Element not found for key press":
        "The place of this step is not on the page. The site may have changed. Open the step and show it again with the mouse",
    "Element not found for extract_text":
        "What this step reads is not on the page: the site has removed it or has changed. Open the page and look",
}


def _system(body: str) -> str:
    found = _SYSTEM.fullmatch(body)
    words = next((words for numbers, words in _REFUSALS.items() if found and found[2] in numbers), "")
    if not words:
        return body
    name = re.split(r"[\\\\/]+", found["path"] or "")[-1].removesuffix(".part")[:120]  # .part: a file that is not ready yet
    return found["start"] + (words.format(name) if name else words.replace(": {}", ""))


def _place(body: str) -> str:
    if body in _STEPS:
        return _STEPS[body]
    missing = re.fullmatch(r"Selector (.+) not found", body, re.S)
    if not missing:
        return body
    if re.fullmatch(r"table(?: >> nth=\d+)?", missing[1]):
        return "There is no table on this page. Check the address, or record a task and show what to save with the mouse"
    return f"This is not on the page: {missing[1][:120]}. The site may have changed or loads for long"


def explain(text: str) -> str:
    """Plain words for a known technical error; any other text comes back unchanged."""
    step = re.match(r"Step \d+: |Scenario [^\n]+? (?:stopped at )?step \d+: |Cannot start [^\n]{1,200}?: (?=[A-Z]\w+\.\w+: |[A-Z]\w*Error\b|net::|NS_ERROR|Invalid timezone ID|\w+ start failed)", text)  # the second one is of the log
    start = step[0] if step else ""
    body = text[len(start):]
    if " (artifacts: " in body:  # the folder with the screenshot has its own button
        body = re.sub(r"\s*\(artifacts: .*\)\s*\Z", "", body, flags=re.S)
    body = _place(_system(_KIND.sub("", body)))
    if "Native" in body:
        for refusal, words in _GLINT.items():
            body = body.replace(refusal, words)
        body = re.sub(r"\bNative (?=[a-zA-Z])", "Glint ", body)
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
