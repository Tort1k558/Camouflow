"""Known AI providers, so that nobody has to find an address and the name of a model by himself."""

from __future__ import annotations

import re
from typing import List

import httpx

from app.services import internet
from app.services.ai_agent.llm import LLMError, base_address

# Addresses were checked on 28 December 2026. Every provider lists its models at /models.
PROVIDERS = (
    {"name": "OpenRouter", "url": "https://openrouter.ai/api/v1", "keys": "https://openrouter.ai/settings/keys"},
    {"name": "OpenAI", "url": "https://api.openai.com/v1", "keys": "https://platform.openai.com/api-keys"},
    {"name": "DeepSeek", "url": "https://api.deepseek.com/v1", "keys": "https://platform.deepseek.com/api_keys"},
    {"name": "Z.AI (GLM)", "url": "https://api.z.ai/api/paas/v4", "keys": "https://z.ai/manage-apikey/apikey-list"},
    {"name": "Groq", "url": "https://api.groq.com/openai/v1", "keys": "https://console.groq.com/keys"},
    {"name": "Mistral", "url": "https://api.mistral.ai/v1", "keys": "https://console.mistral.ai/api-keys"},
    {"name": "Ollama", "url": "http://localhost:11434/v1", "keys": ""},
    {"name": "", "url": "", "keys": ""},  # any other address
)
NO_KEY = "The provider did not accept the key"
NO_MONEY = "The provider refuses: check the balance and the limits of your account"
NO_ANSWER = "The provider does not answer. Check the address and your internet"
THEIR_TROUBLE = "The provider has a failure or too many requests now. Try again in a few minutes"
NO_MODELS = "The provider did not send a list of models. Check the address"
NOT_USEFUL = "This model does not follow the instructions. Choose another one"

# They answer with pictures, sound or numbers, or work only in a special way.
_OTHER = re.compile(r"embed|whisper|tts|speech|audio|transcri|image|vision-exp|banana|dall-e|sora|veo|video|moderation|realtime|rerank|guard|ocr|:batch|:tee|search-preview|seedance|seedream|suno|kling|hailuo|flux|midjourney|music|lyria|imagen|-live|translate|toolcall|eleven_|voice|babbage|davinci|instruct-0", re.I)
_SMALL = re.compile(r"flash|mini|lite|small|haiku|fast", re.I)  # cheap ones; enough for simple pages


def explain(error: Exception) -> str:
    """What to do, instead of a code of HTTP."""
    text = str(error)
    if re.search(r"HTTP 40[13]\b", text):
        return NO_KEY
    if re.search(r"HTTP (402|429)\b", text):
        return NO_MONEY
    if "invalid actions" in text or "empty content" in text:
        return NOT_USEFUL
    if re.search(r"HTTP 5\d\d\b", text):
        return THEIR_TROUBLE
    if "request failed" in text:
        return NO_ANSWER
    return text[:300]


def usable(names: List[str]) -> List[str]:
    """Models that write text, free and cheap ones first; otherwise in the order of the provider."""
    seen = [name for name in dict.fromkeys(names) if name and not _OTHER.search(name)]
    return sorted(seen, key=lambda name: (not name.endswith(":free"), not _SMALL.search(name)))


def list_models(url: str, key: str, transport: httpx.BaseTransport | None = None) -> List[str]:
    try:
        with httpx.Client(timeout=30, transport=transport, **internet.settings_for(base_address(url))) as client:
            answer = client.get(base_address(url) + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
    except (httpx.HTTPError, OSError, ValueError) as error:
        raise LLMError(NO_ANSWER) from error
    if answer.status_code != 200:
        raise LLMError(explain(LLMError(f"provider returned HTTP {answer.status_code}")) if answer.status_code != 404 else NO_MODELS)
    try:
        found = usable([str(row["id"]) for row in answer.json()["data"]])
    except (ValueError, KeyError, TypeError) as error:
        raise LLMError(NO_MODELS) from error
    if not found:
        raise LLMError(NO_MODELS)
    return found
