"""News of repeating tasks in the Telegram of the person, through a bot that belongs to this person.

Nothing goes through a server of CamouFlow. The address of every request holds the key of the bot, so errors are told in
our own words and the address is never written anywhere.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, Tuple

import httpx

API = "https://api.telegram.org"
_KEY = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,64}")
_USUAL = re.compile(r"\d{6,12}:AA[A-Za-z0-9_-]{33}")  # a pasted message loses its line ends, and the next word sticks to the key
LONGEST = 3500
logging.getLogger("httpx").setLevel(logging.WARNING)  # at INFO it writes the address of every request, and the key is in it


class TelegramError(ValueError):
    pass


class NobodyWrote(TelegramError):
    """The key is right; the person has to open the bot."""


def key_of(text: str) -> str:
    """People copy the whole message of @BotFather."""
    found = _USUAL.search(str(text or "")) or _KEY.search(str(text or ""))
    if not found:
        raise TelegramError("This is not the key of a bot. It looks like 123456789:AAH...")
    return found[0]


def _ask(key: str, method: str, body: Dict[str, Any]) -> Any:
    try:
        answer = httpx.post(f"{API}/bot{key}/{method}", json=body, timeout=20)
        data = answer.json()
    except (httpx.HTTPError, ValueError):
        raise TelegramError("Telegram does not answer. Check the internet. If Telegram opens only with a VPN, turn it on for the whole computer") from None
    if isinstance(data, dict) and data.get("ok"):
        return data.get("result")
    code = data.get("error_code") if isinstance(data, dict) else 0
    if code in (401, 404):
        raise TelegramError("Telegram does not know this key. Copy it from @BotFather again")
    if code == 403:
        raise TelegramError("The bot is blocked in Telegram. Open it and press Start")
    if code == 409:
        raise TelegramError("Another program reads the messages of this bot. Make a new bot in @BotFather")
    if code == 429:
        raise TelegramError("Telegram asks to wait: too many messages")
    raise TelegramError("Telegram refused the message")


def find_chat(key: str) -> Tuple[str, str]:
    """The last person who wrote to the bot. Only a private chat: news must not appear in a group by mistake."""
    for update in reversed(_ask(key, "getUpdates", {"timeout": 0, "allowed_updates": ["message"]}) or []):
        chat = ((update or {}).get("message") or {}).get("chat") or {}
        if chat.get("type") == "private" and isinstance(chat.get("id"), int):
            return str(chat["id"]), str(chat.get("first_name") or chat.get("username") or chat["id"])[:60]
    raise NobodyWrote("Nobody has written to the bot yet. Open it, press Start or write any word")


def bot_name(key: str) -> str:
    """The name for a link to the bot; it also tells whether the key is right."""
    name = str((_ask(key, "getMe", {}) or {}).get("username") or "")
    return name if re.fullmatch(r"[A-Za-z0-9_]{3,64}", name) else ""


def send(key: str, chat: str, text: str) -> None:
    _ask(key, "sendMessage", {"chat_id": chat, "text": text[:LONGEST], "disable_web_page_preview": True})
