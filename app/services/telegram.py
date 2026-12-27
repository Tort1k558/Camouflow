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
LONGEST = 3500
logging.getLogger("httpx").setLevel(logging.WARNING)  # at INFO it writes the address of every request, and the key is in it


class TelegramError(ValueError):
    pass


def key_of(text: str) -> str:
    """People copy the whole message of @BotFather."""
    found = _KEY.search(str(text or ""))
    if not found:
        raise TelegramError("This is not the key of a bot. It looks like 123456789:AAH...")
    return found[0]


def _ask(key: str, method: str, body: Dict[str, Any]) -> Any:
    try:
        answer = httpx.post(f"{API}/bot{key}/{method}", json=body, timeout=20)
        data = answer.json()
    except (httpx.HTTPError, ValueError):
        raise TelegramError("Telegram does not answer. Check the internet connection of this computer") from None
    if isinstance(data, dict) and data.get("ok"):
        return data.get("result")
    code = data.get("error_code") if isinstance(data, dict) else 0
    if code in (401, 404):
        raise TelegramError("Telegram does not know this key. Copy it from @BotFather again")
    if code == 403:
        raise TelegramError("The bot is blocked in Telegram. Open it and press Start")
    if code == 429:
        raise TelegramError("Telegram asks to wait: too many messages")
    raise TelegramError("Telegram refused the message")


def find_chat(key: str) -> Tuple[str, str]:
    """The last person who wrote to the bot. Only a private chat: news must not appear in a group by mistake."""
    for update in reversed(_ask(key, "getUpdates", {"timeout": 0, "allowed_updates": ["message"]}) or []):
        chat = ((update or {}).get("message") or {}).get("chat") or {}
        if chat.get("type") == "private" and isinstance(chat.get("id"), int):
            return str(chat["id"]), str(chat.get("first_name") or chat.get("username") or chat["id"])[:60]
    raise TelegramError("The bot has no messages yet. Open it in Telegram, press Start, then press Connect again")


def send(key: str, chat: str, text: str) -> None:
    _ask(key, "sendMessage", {"chat_id": chat, "text": text[:LONGEST], "disable_web_page_preview": True})
