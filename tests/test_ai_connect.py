"""Connecting an AI provider without knowing addresses and names of models."""
import httpx
import pytest

from app.services.ai_agent import providers
from app.services.ai_agent.llm import LLMError
from app.ui.bridge import ai_connect


def answering(status, body):
    seen = []

    def handle(request):
        seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handle), seen


def test_the_list_is_asked_with_the_key_and_begins_with_free_and_cheap():
    names = ["big-1", "text-embedding-3", "small-mini", "whisper-1", "z/large:free", "x/flash:batch", "suno-mini", "gemini-live", "big-1"]
    transport, seen = answering(200, {"data": [{"id": name} for name in names]})
    assert providers.list_models("https://ai.example/v1/", "k1", transport) == ["z/large:free", "small-mini", "big-1"]
    assert str(seen[0].url) == "https://ai.example/v1/models" and seen[0].headers["authorization"] == "Bearer k1"


def test_without_a_key_nothing_is_sent_as_a_key():
    transport, seen = answering(200, {"data": [{"id": "llama"}]})
    assert providers.list_models("http://localhost:11434/v1", "", transport) == ["llama"]
    assert "authorization" not in seen[0].headers


@pytest.mark.parametrize("status, body, told", [(401, {}, providers.NO_KEY), (403, {}, providers.NO_KEY), (402, {}, providers.NO_MONEY), (429, {}, providers.NO_MONEY),
                                               (503, {}, providers.THEIR_TROUBLE), (404, {}, providers.NO_MODELS), (200, {"x": 1}, providers.NO_MODELS), (200, {"data": [{"id": "tts-1"}]}, providers.NO_MODELS)])
def test_a_failure_says_what_to_do(status, body, told):
    with pytest.raises(LLMError) as caught:
        providers.list_models("https://ai.example/v1", "k", answering(status, body)[0])
    assert str(caught.value) == told and providers.explain(caught.value) == told


def test_every_known_provider_has_a_safe_address():
    for row in providers.PROVIDERS:
        assert row["name"] == "" or row["url"].startswith("https://") or row["url"].startswith("http://localhost:")
        assert row["keys"] == "" or row["keys"].startswith("https://")


def bridge(monkeypatch):
    made, saved = ai_connect.AIConnectBridge(), []
    monkeypatch.setattr(ai_connect.db, "db_set_settings", saved.append)
    return made, saved


def test_nothing_is_saved_until_the_model_has_answered(monkeypatch):
    made, saved = bridge(monkeypatch)
    done = []
    made.connected.connect(lambda: done.append(1))
    made._turn = 3
    made._accept(3, None, providers.NO_KEY)
    assert made.error == providers.NO_KEY and not saved and not done
    made._accept(2, {"ai_model": "late"}, "")  # the window was closed meanwhile
    assert not saved and not done
    made._accept(3, {"ai_model": "good"}, "")
    assert saved == [{"ai_model": "good"}] and done == [1]


def test_a_wrong_address_is_not_asked(monkeypatch):
    made, _ = bridge(monkeypatch)
    monkeypatch.setattr(made, "_ask", lambda work: pytest.fail("asked"))
    made.findModels("ai.example/v1", "k")
    assert "http" in made.error
