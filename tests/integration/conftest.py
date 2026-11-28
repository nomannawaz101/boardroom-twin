"""Shared fixture: the scripted fake model in place of the live one, and no real waits."""

from collections.abc import Iterator

import pytest

from app import app
from llm.client import Runtime
from llm.fake import FakeChatModel, FakeClock, FakeStep
from services import runtime as wiring


class Scripted:
    def __init__(self) -> None:
        self.model = FakeChatModel([])

    def load(self, script: list[FakeStep]) -> FakeChatModel:
        self.model = FakeChatModel(script)
        return self.model


async def no_wait(seconds: float) -> None:
    return None


def fake_runtime(model: FakeChatModel) -> Runtime:
    """The fake model on a fake clock: waits and pacing take no real time."""
    clock = FakeClock()
    return Runtime(model=model, sleep=clock.sleep, clock=clock)


@pytest.fixture
def scripted() -> Iterator[Scripted]:
    holder = Scripted()
    app.dependency_overrides[wiring.make_runtime] = lambda: fake_runtime(holder.model)
    yield holder
    app.dependency_overrides.clear()
