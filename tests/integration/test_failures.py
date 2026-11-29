"""Busy and failure states on the server (Phase 6, item 4). Fake model and fake clock only."""

import asyncio
from typing import Any

from pydantic import BaseModel

import config
from domain.errors import cause_of
from llm.client import Runtime, run_agent
from llm.fake import FakeChatModel, FakeClock, fail, reply_json
from tests.conftest import jitters
from tests.integration.conftest import Scripted
from tests.integration.test_revise import (  # noqa: F401 - round_one is a fixture
    BID_ROUND_ONE,
    NO_MORE,
    REVOTE_ONE,
    revise,
    round_one,
)


class Answer(BaseModel):
    value: int


def ask(model: FakeChatModel, clock: FakeClock, seconds_in: float = 0.0) -> Any:  # noqa: ANN401
    start = clock.now - seconds_in
    runtime = Runtime(model=model, sleep=clock.sleep, clock=clock, started_at=start)
    return asyncio.run(run_agent("solution_architect", "s", "u", Answer, runtime=runtime))


# --- Jitter on every retry wait ---


def test_every_retry_wait_has_0_to_1_s_of_seeded_jitter() -> None:
    clock = FakeClock()
    model = FakeChatModel([fail("rate_limit"), fail("server"), reply_json({"value": 1})])
    result = ask(model, clock)
    assert result.answer == Answer(value=1)
    first, second = jitters(2)
    assert clock.waits == [
        config.RATE_LIMIT_BASE_WAIT_S + first,
        config.MODEL_ERROR_BASE_WAIT_S + second,
    ]
    assert all(0.0 <= j <= config.RETRY_JITTER_S for j in jitters(50))


def test_the_default_jitter_stays_between_0_and_1_s() -> None:
    runtime = Runtime(model=FakeChatModel([]))
    values = [runtime.jitter() for _ in range(200)]
    assert min(values) >= 0.0 and max(values) <= config.RETRY_JITTER_S
    assert len(set(values)) > 1


# --- A wait never runs past the request deadline ---


def test_a_retry_wait_that_would_pass_the_deadline_is_not_started() -> None:
    clock = FakeClock()
    started = clock.now
    left = config.MIN_CALL_S + 0.5  # room for one call, not for a wait and another call
    seconds_in = config.REQUEST_DEADLINE_S - left
    step = ask(FakeChatModel([fail("server"), reply_json({"value": 1})]), clock, seconds_in).step
    assert clock.waits == []  # no wait started
    assert step.status == "failed" and step.error.startswith("deadline:")
    assert cause_of(step.error) == "timed_out"
    assert clock.now - started <= left  # the request ends inside its deadline


def test_one_slow_call_is_busy_and_the_deadline_is_timed_out() -> None:
    assert cause_of("timeout: the model service did not answer after every retry") == (
        "service_busy"
    )
    assert cause_of("deadline: the model service did not answer after every retry") == ("timed_out")


# --- A failed round keeps its steps in the run record ---


def test_a_failed_re_vote_keeps_the_editor_and_every_seat_step(
    scripted: Scripted,
    round_one: dict[str, Any],  # noqa: F811
) -> None:
    script = [reply_json(BID_ROUND_ONE), reply_json(NO_MORE)] + [fail("timeout")] * 80
    body = revise(scripted, round_one, 1, script)
    assert body["failed"]["round"] == 1
    agents = [s["agent"] for s in body["steps"]]
    assert agents[0] == "bid_manager"
    assert len(agents) == 1 + len(REVOTE_ONE)
    assert body["state"]["steps"] == [*round_one["steps"], *body["steps"]]


def test_the_daily_quota_in_the_re_vote_keeps_the_editor_step(
    scripted: Scripted,
    round_one: dict[str, Any],  # noqa: F811
) -> None:
    script = [reply_json(BID_ROUND_ONE), reply_json(NO_MORE), fail("quota_exhausted")]
    body = revise(scripted, round_one, 1, script)
    assert body["failed"]["cause"] == "quota_exhausted"
    [editor] = body["steps"]
    assert editor["agent"] == "bid_manager" and editor["status"] != "failed"
    assert body["state"]["steps"][-1] == editor
