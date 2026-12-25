"""Some providers lose the system message; the rules must reach the model anyway."""
import asyncio
import json

from app.services.ai_agent.llm import LLMClient, LLMConfig, _rules_in_user

MESSAGES = [{"role": "system", "content": "RULES"}, {"role": "user", "content": "TASK"}]
GOOD = json.dumps({"thought": "", "action": {"name": "wait", "seconds": 1}})


def client(loses_system):
    sent = []

    async def transport(method, url, headers, payload):
        messages = payload["messages"]
        sent.append(messages)
        seen = [m["content"] for m in messages if m["role"] != "system" or not loses_system]
        return 200, {"choices": [{"message": {"content": GOOD if any("RULES" in text for text in seen) else "| a | table |"}}]}
    return LLMClient(LLMConfig(base_url="https://llm.test/v1", api_key="k", model="m"), transport=transport), sent


def test_the_rules_move_and_stay_there():
    llm, sent = client(loses_system=True)
    assert asyncio.run(llm.next_action(MESSAGES))[1]["name"] == "wait"
    assert [m["role"] for m in sent[1]] == ["user", "assistant", "user"] and sent[1][0]["content"] == "RULES\n\nTASK"
    asyncio.run(llm.next_action(MESSAGES))
    assert len(sent) == 3 and sent[2] == [{"role": "user", "content": "RULES\n\nTASK"}]
    assert MESSAGES[1]["content"] == "TASK"


def test_ordinary_providers_get_the_system_message():
    llm, sent = client(loses_system=False)
    asyncio.run(llm.next_action(MESSAGES))
    assert sent == [MESSAGES]


def test_nothing_is_lost_without_a_message_to_put_the_rules_in():
    for messages in ([{"role": "system", "content": "RULES"}], [{"role": "system", "content": "RULES"}, {"role": "user", "content": [{"type": "image"}]}]):
        assert _rules_in_user(messages) == messages
