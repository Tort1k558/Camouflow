"""Why a proxy does not work, in words that a person can act on."""

from __future__ import annotations


def reason(text: str) -> str:
    lowered = str(text or "").lower()
    for words, answer in (
        (("402", "payment required"), "The proxy is not paid"),
        (("407", "auth", "credential", "username"), "Wrong login or password"),
        (("ruleset", "not allowed"), "Access refused: check login and payment"),
        (("timed out", "timeout", "10060"), "No answer in time"),
        (("refused", "10061"), "Connection refused"),
        (("getaddrinfo", "name or service", "resolve"), "Address not found"),
        (("reset", "10054", "closed", "invalid response headers"), "Connection was closed"),
    ):
        if any(word in lowered for word in words):
            return answer
    return str(text or "")[:120]
