"""Minimal OpenAI-compatible chat client for the AI agent.

One transport, no SDK: works with GLM, OpenAI, OpenRouter, Groq, DeepSeek and
a local Ollama (its /v1 endpoint) — anything speaking /chat/completions, and
services or models that speak only /responses. What a model refuses is left out
and remembered: a person cannot know that gpt-5 takes no "temperature".
The model is asked to answer with a single JSON object (see actions.py);
we parse strictly and retry once with the validation error as feedback.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import httpx

from app.services import internet
from app.services.ai_agent.actions import ActionError, validate_action

DEFAULT_TIMEOUT_S = 90.0
JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


class LLMError(RuntimeError):
    """The provider could not be reached or kept returning unusable output."""


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    timeout_s: float = DEFAULT_TIMEOUT_S

    def sanitized(self) -> str:
        return f"model={self.model} base={self.base_url}"


Transport = Callable[[str, str, Dict[str, str], Dict[str, Any]], Awaitable[Tuple[int, Any]]]


def configured_llm_config(timeout_s=DEFAULT_TIMEOUT_S):
    from app.storage.db import db_get_setting

    return LLMConfig(
        base_url=db_get_setting("ai_base_url") or "",
        api_key=db_get_setting("ai_api_key") or "",
        model=db_get_setting("ai_model") or "",
        timeout_s=timeout_s,
    )


_learned: Dict[Tuple[str, str], frozenset] = {}  # by address and model: what it needs otherwise


def base_address(url: str) -> str:
    """People paste the whole address of a request from the pages of a provider."""
    return re.sub(r"/(?:chat/completions|responses|models)$", "", url.strip().rstrip("/")).rstrip("/")


def _refusal(status: int, body: Any, known: frozenset) -> str:
    """What to do otherwise after this refusal, or nothing."""
    text = json.dumps(body, ensure_ascii=False).lower() if body else ""
    if status in (400, 422):
        if "temperature" in text and "no temperature" not in known:
            return "no temperature"
        if "max_completion_tokens" in text and "max_completion_tokens" not in known:
            return "max_completion_tokens"
    if "responses" not in known and (status in (404, 405) or status == 400 and any(word in text for word in ("/responses", "responses api", "not a chat model"))):
        return "responses"
    return ""


def _like_chat(body: Any) -> Any:
    """An answer of /responses in the shape of /chat/completions."""
    if not isinstance(body, dict) or not isinstance(body.get("output"), list):
        return body
    parts = [part for item in body["output"] if isinstance(item, dict) and item.get("type") == "message" for part in item.get("content") or []]
    text = "".join(str(part.get("text") or "") for part in parts if isinstance(part, dict) and part.get("type") == "output_text")
    usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
    return {"choices": [{"message": {"content": text}}],
            "usage": {"prompt_tokens": usage.get("input_tokens"), "completion_tokens": usage.get("output_tokens")}}


def _rules_in_user(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The same conversation with the system text at the beginning of the first message of the person."""
    rules = "\n\n".join(str(message.get("content") or "") for message in messages if message.get("role") == "system")
    rest = [dict(message) for message in messages if message.get("role") != "system"]
    first = next((message for message in rest if message.get("role") == "user"), None)
    if not rules or first is None or not isinstance(first.get("content"), str):
        return [dict(message) for message in messages]
    first["content"] = rules + "\n\n" + first["content"]
    return rest


class LLMClient:
    def __init__(self, config: LLMConfig, transport: Optional[Transport] = None, answer_limit: int = 0) -> None:
        self._answer_limit = answer_limit
        self.requests = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.config = config
        self._transport = transport or self._http_transport
        self._rules_in_user = False  # this provider loses system messages

    async def _http_transport(self, method: str, url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> Tuple[int, Any]:
        async with httpx.AsyncClient(timeout=self.config.timeout_s, **internet.settings_for(url)) as client:
            response = await client.request(method, url, headers=headers, json=payload)
            try:
                body = response.json()
            except ValueError as exc:
                raise LLMError(f"provider returned non-JSON HTTP {response.status_code}") from exc
            return response.status_code, body

    async def next_action(self, messages: List[Dict[str, Any]], element_count: int = 250) -> Tuple[str, Dict[str, Any]]:
        """Ask the model for one action. Returns (thought, validated action).

        Retries once on malformed/invalid JSON before giving up.
        """
        work = _rules_in_user(messages) if self._rules_in_user else list(messages)
        last_error = ""
        for _attempt in range(2):
            status, body = await self._call(work)
            content = self._content(status, body)
            thought, action, error = self._parse(content, element_count)
            if action is not None:
                return thought, action
            last_error = error
            if not self._rules_in_user and any(message.get("role") == "system" for message in work):
                # Some providers drop system messages for some models. Then the model has seen neither the
                # format nor the rules that protect a person from texts on pages.
                self._rules_in_user = True
                work = _rules_in_user(work)
            # Feed the failure back so the model can correct itself once.
            work = work + [
                {"role": "assistant", "content": content[:2000]},
                {"role": "user", "content": f"Invalid reply: {last_error}. Your reply was rejected; no action was executed and no data was saved. Correct the rejected action, do not advance as if it succeeded. Answer again with ONE JSON object: {{\"thought\": \"...\", \"action\": {{...}}}}."},
            ]
        raise LLMError(f"LLM kept returning invalid actions ({last_error})")

    async def _call(self, messages: List[Dict[str, Any]]) -> Tuple[int, Any]:
        base = base_address(self.config.base_url)
        if not base or not self.config.model.strip():
            raise LLMError("AI provider is not configured (base URL / model)")
        place = (base, self.config.model.strip())
        known, refused = _learned.get(place, frozenset()), None
        while True:
            status, body = await self._send(base, messages, known)
            if status == 200:
                _learned[place] = known
                return status, body
            refused = refused or (status, body)
            otherwise = _refusal(status, body, known)
            if not otherwise:
                return refused  # the first refusal says more than one of an address that is not there
            known = known | {otherwise}

    async def _send(self, base: str, messages: List[Dict[str, Any]], known: frozenset) -> Tuple[int, Any]:
        headers = {"Authorization": f"Bearer {self.config.api_key}"} if self.config.api_key else {}
        payload: Dict[str, Any] = {"model": self.config.model.strip()}
        if "no temperature" not in known:
            payload["temperature"] = 0
        if "responses" in known:
            url = f"{base}/responses"
            payload.update(input=messages, store=False)
            limit = "max_output_tokens"
        else:
            url = f"{base}/chat/completions"
            payload["messages"] = messages
            limit = "max_completion_tokens" if "max_completion_tokens" in known else "max_tokens"
        if self._answer_limit:  # the newer names also count what the model thinks before it answers
            payload[limit] = self._answer_limit * (1 if limit == "max_tokens" else 4)
        try:
            self.requests += 1
            status, body = await self._transport("POST", url, headers, payload)
            if "responses" in known and status == 200:
                body = _like_chat(body)
            usage = body.get("usage") if isinstance(body, dict) else None
            usage = usage if isinstance(usage, dict) else {}
            self.prompt_tokens += self._token_count(usage.get("prompt_tokens"))
            self.completion_tokens += self._token_count(usage.get("completion_tokens"))
            return status, body
        except LLMError:
            raise
        except (httpx.HTTPError, asyncio.TimeoutError, OSError) as exc:
            raise LLMError(f"provider request failed: {exc}") from exc

    @staticmethod
    def _token_count(value):
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0

    def _content(self, status: int, body: Any) -> str:
        if status != 200:
            detail = json.dumps(body)[:500] if body else ""
            raise LLMError(f"provider returned HTTP {status} {detail}")
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected provider response shape: {json.dumps(body)[:300]}") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("provider returned empty content")
        return content

    def _parse(self, content: str, element_count: int) -> Tuple[str, Optional[Dict[str, Any]], str]:
        """Returns (thought, action dict or None, error text)."""
        text = content.strip()
        fence = JSON_FENCE_RE.search(text)
        if fence:
            text = fence.group(1).strip()
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return "", None, "no JSON object found"
        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            return "", None, f"broken JSON: {exc}"
        if not isinstance(data, dict) or not isinstance(data.get("action"), dict):
            return "", None, 'missing "action" object'
        thought = str(data.get("thought") or "")[:500]
        try:
            return thought, validate_action(data["action"], element_count), ""
        except ActionError as exc:
            return thought, None, str(exc)
