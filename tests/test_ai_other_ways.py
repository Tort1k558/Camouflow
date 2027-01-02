"""Services that refuse a parameter or speak only the newer protocol. The refusals are those of the real ones."""
import asyncio
import json

import pytest

from app.services.ai_agent import llm
from app.services.ai_agent.llm import LLMClient, LLMConfig, base_address

TEMPERATURE = {"error": {"message": "Unsupported value: 'temperature' does not support 0 with this model. Only the default (1) value is supported.", "param": "temperature"}}
TOKENS = {"error": {"message": "Unsupported parameter: 'max_tokens' is not supported with this model. Use 'max_completion_tokens' instead."}}
NOT_CHAT = {"error": {"message": "This is not a chat model and thus not supported in the v1/chat/completions endpoint."}}
ANSWER = {"output": [{"type": "reasoning", "summary": []}, {"type": "message", "content": [{"type": "output_text", "text": "o"}, {"type": "output_text", "text": "k"}]}],
          "usage": {"input_tokens": 7, "output_tokens": 2}}


@pytest.fixture(autouse=True)
def forget(monkeypatch):
    monkeypatch.setattr(llm, "_learned", {})


def service(strict=(), chat=True, responses=True, refusal=(404, NOT_CHAT)):
    asked = []

    async def transport(method, url, headers, payload):
        asked.append((url.rsplit("/v1", 1)[1], payload))
        new = url.endswith("/responses")
        if new and not responses or not new and not chat:
            return refusal if not new else (404, {"error": {"message": "Invalid URL"}})
        if "temperature" in strict and "temperature" in payload:
            return 400, TEMPERATURE
        if "tokens" in strict and "max_tokens" in payload:
            return 400, TOKENS
        return 200, ANSWER if new else {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 7, "completion_tokens": 2}}
    return asked, transport


def ask(transport, **options):
    client = LLMClient(LLMConfig("https://ai.test/v1", "key", "m"), transport=transport, **options)
    status, body = asyncio.run(client._call([{"role": "user", "content": "hi"}]))
    return client, status, body


@pytest.mark.parametrize("rules, requests", [({}, 1), ({"strict": ("temperature",)}, 2), ({"strict": ("temperature", "tokens")}, 3), ({"chat": False}, 2),
                                             ({"chat": False, "strict": ("temperature",)}, 3), ({"chat": False, "refusal": (400, NOT_CHAT)}, 2)])
def test_the_model_answers_and_the_next_time_is_asked_at_once(rules, requests):
    asked, transport = service(**rules)
    client, status, body = ask(transport, answer_limit=100)
    assert client._content(status, body) == "ok" and len(asked) == requests and (client.prompt_tokens, client.completion_tokens) == (7, 2)
    ask(transport, answer_limit=100)
    assert len(asked) == requests + 1  # another client, the same service


def test_the_newer_protocol_keeps_nothing_at_the_provider():
    asked, transport = service(chat=False)
    ask(transport, answer_limit=100)
    path, payload = asked[-1]
    assert path == "/responses" and payload["store"] is False and payload["max_output_tokens"] == 400 and "messages" not in payload


@pytest.mark.parametrize("status, body", [(404, {"error": "model not found"}), (401, {"error": "bad key"}), (429, {}), (400, {"error": "context too long"})])
def test_a_real_error_is_the_one_that_is_told(status, body):
    asked, transport = service(chat=False, responses=False, refusal=(status, body))
    _, told, words = ask(transport)
    assert (told, words) == (status, body) and len(asked) == (2 if status == 404 else 1) and not llm._learned


@pytest.mark.parametrize("pasted", ["https://ai.test/v1", " https://ai.test/v1/ ", "https://ai.test/v1/chat/completions", "https://ai.test/v1/responses/", "https://ai.test/v1/models"])
def test_the_whole_address_of_a_request_is_understood(pasted):
    assert base_address(pasted) == "https://ai.test/v1"
