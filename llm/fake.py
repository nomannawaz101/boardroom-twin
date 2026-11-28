"""Scripted fake model: canned replies and failures, so every path is tested for free."""

import json
from collections import deque
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from llm.client import ChatReply, ChatRequest, ErrorKind, ModelCallError, ToolCall

FAKE_TOKENS_IN = 100
FAKE_TOKENS_OUT = 50

FakeStep = ChatReply | ModelCallError


class ScriptExhausted(Exception):
    """The test asked the fake model for more replies than it scripted."""


class FakeChatModel:
    def __init__(self, script: Iterable[FakeStep]) -> None:
        self._script = deque(script)
        self.requests: list[ChatRequest] = []

    async def complete(self, request: ChatRequest) -> ChatReply:
        self.requests.append(request)
        if not self._script:
            raise ScriptExhausted()
        step = self._script.popleft()
        if isinstance(step, ModelCallError):
            raise step
        # Like a real service, the reply names the model that answered (the one asked for,
        # unless the script says otherwise).
        return step if step.model else replace(step, model=request.model)


def reply_text(text: str, finish_reason: str = "stop") -> ChatReply:
    return ChatReply(
        content=text,
        tool_calls=[],
        finish_reason=finish_reason,
        tokens_in=FAKE_TOKENS_IN,
        tokens_out=FAKE_TOKENS_OUT,
        assistant_message={"role": "assistant", "content": text},
    )


def reply_json(value: dict[str, Any]) -> ChatReply:
    return reply_text(json.dumps(value))


def reply_tool(name: str, arguments: dict[str, Any], call_id: str = "call_1") -> ChatReply:
    call = ToolCall(id=call_id, name=name, arguments=json.dumps(arguments))
    message = {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": call.arguments},
            }
        ],
    }
    return ChatReply(
        content="",
        tool_calls=[call],
        finish_reason="tool_calls",
        tokens_in=FAKE_TOKENS_IN,
        tokens_out=FAKE_TOKENS_OUT,
        assistant_message=message,
    )


def fail(kind: ErrorKind, retry_after: float | None = None) -> ModelCallError:
    return ModelCallError(kind, retry_after)


class FakeClock:
    """A clock for tests: time moves only when code sleeps, so pacing never really waits."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += max(0.0, seconds)
