"""Phase 10b: per-agent call settings, first-call caps and the cost-limit stop line."""

import asyncio
from types import SimpleNamespace
from typing import Any

from openai.types.chat import ChatCompletion
from pydantic import BaseModel

import config
from llm.client import ChatRequest, Runtime, run_agent
from llm.fake import FakeChatModel, FakeClock, reply_json
from llm.gateway import GatewayModel


class Answer(BaseModel):
    value: int = 0


def first_request(agent_id: str) -> ChatRequest:
    clock = FakeClock()
    model = FakeChatModel([reply_json({"value": 1})])
    asyncio.run(
        run_agent(
            agent_id, "s", "u", Answer, runtime=Runtime(model=model, sleep=clock.sleep, clock=clock)
        )
    )
    return model.requests[0]


def test_scoring_seats_ask_for_low_reasoning_and_the_others_keep_the_defaults() -> None:
    for seat in ("cfo", "vp_director", "enterprise_architect"):
        assert first_request(seat).options == {"reasoning_effort": "low", "temperature": 0.2}
    for agent in ("procurement", "security", "business_analyst", "delivery_manager", "bid_manager"):
        assert first_request(agent).options == {}


def test_the_long_answers_get_room_on_the_first_call() -> None:
    assert first_request("proposal_manager").max_tokens == 6000
    assert first_request("bid_manager").max_tokens == 6000
    assert first_request("solution_architect").max_tokens == config.MAX_OUT_DEFAULT


def test_the_gateway_sends_the_agents_options_with_the_request() -> None:
    sent: dict[str, Any] = {}

    async def create(**kwargs: Any) -> ChatCompletion:  # noqa: ANN401
        sent.update(kwargs)
        return ChatCompletion.model_validate(
            {
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": "m",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "{}"},
                    }
                ],
            }
        )

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    request = ChatRequest(
        model="m",
        messages=[],
        max_tokens=10,
        tools=None,
        json_mode=True,
        options={"reasoning_effort": "low", "temperature": 0.2},
    )
    asyncio.run(GatewayModel(client).complete(request))  # type: ignore[arg-type]
    assert sent["reasoning_effort"] == "low" and sent["temperature"] == 0.2
    assert sent["response_format"] == {"type": "json_object"}


def test_the_cost_limit_stop_line_is_plain_words() -> None:
    from domain.loop import STOP_LINES

    assert STOP_LINES["guard"] == "The run reached its per-run cost limit."
    assert config.RUN_COST_CAP_USD == 0.60
