"""Rate limits, the daily quota, pacing, the shared pause, the call cap and the request deadline
(Phase 4d, items 1 to 5). Fake model and fake clock only: nothing waits for real."""

import asyncio

import pytest
from pydantic import BaseModel

import config
from domain.errors import CallCapReached, QuotaExhausted
from llm.client import ChatReply, ChatRequest, Runtime, run_agent
from llm.fake import FakeChatModel, FakeClock, FakeStep, fail, reply_json, reply_text
from llm.gateway import rate_limit_error
from llm.pacing import Pacer, pacer_for
from tests.conftest import jitters

AGENT = "solution_architect"


class Answer(BaseModel):
    value: int


def runtime(script: list[FakeStep], clock: FakeClock | None = None, **options: object) -> Runtime:
    clock = clock or FakeClock()
    return Runtime(model=FakeChatModel(script), sleep=clock.sleep, clock=clock, **options)  # type: ignore[arg-type]


def ask(rt: Runtime) -> object:
    return asyncio.run(run_agent(AGENT, "s", "u", Answer, runtime=rt))


# --- 1. Which 429 is which ---


@pytest.mark.parametrize(
    ("text", "header", "kind", "delay"),
    [
        (
            "Quota exceeded: GenerateRequestsPerDayPerProjectPerModel-FreeTier",
            None,
            "quota_exhausted",
            None,
        ),
        ("You exceeded your daily quota.", None, "quota_exhausted", None),
        ("Too many requests. Please retry in 75.2s.", None, "quota_exhausted", None),
        ("Too many requests. Please retry in 12.5s.", None, "rate_limit", 12.5),
        ('{"retryDelay": "7s"} per minute', None, "rate_limit", 7.0),
        ("Too many requests", "3", "rate_limit", 3.0),
        ("Too many requests", None, "rate_limit", None),
    ],
)
def test_a_429_is_the_daily_quota_or_a_per_minute_limit(
    text: str, header: str | None, kind: str, delay: float | None
) -> None:
    error = rate_limit_error(text, header)
    assert (error.kind, error.retry_after) == (kind, delay)


def test_the_daily_quota_is_never_retried() -> None:
    rt = runtime([fail("quota_exhausted"), reply_json({"value": 1})])
    with pytest.raises(QuotaExhausted) as raised:
        ask(rt)
    assert raised.value.cause == "quota_exhausted"
    assert raised.value.message == (
        "The model service has reached its daily limit. Please try again later."
    )
    assert len(rt.model.requests) == 1  # type: ignore[attr-defined]


def test_a_per_minute_limit_waits_the_services_delay_capped_and_retries_twice() -> None:
    clock = FakeClock()
    rt = runtime(
        [fail("rate_limit", 30.0), fail("rate_limit", 4.0), reply_json({"value": 1})], clock
    )
    result = ask(rt)
    assert result.answer == Answer(value=1)  # type: ignore[attr-defined]
    first, second = jitters(2)
    assert clock.waits == [config.RATE_LIMIT_MAX_WAIT_S + first, 4.0 + second]
    step = result.step  # type: ignore[attr-defined]
    assert (step.attempts, step.rate_limit_waits, step.validation_retries) == (3, 2, 0)


def test_a_third_per_minute_limit_fails_the_step_as_busy() -> None:
    rt = runtime([fail("rate_limit")] * 3 + [reply_json({"value": 1})])
    step = ask(rt).step  # type: ignore[attr-defined]
    assert step.status == "failed" and step.rate_limit_waits == config.RATE_LIMIT_RETRIES
    assert step.error.startswith("rate_limit:")
    assert len(rt.model.requests) == 3  # type: ignore[attr-defined]


def test_validation_retries_are_counted_apart_from_rate_limit_waits() -> None:
    rt = runtime([reply_text("not json"), fail("rate_limit", 1.0), reply_json({"value": 2})])
    step = ask(rt).step  # type: ignore[attr-defined]
    assert (step.attempts, step.rate_limit_waits, step.validation_retries) == (3, 1, 1)


# --- 2. One window for every call of a run, the five reviewers included ---


def test_the_window_holds_calls_until_a_minute_after_the_oldest() -> None:
    clock = FakeClock()
    pacer = Pacer(clock=clock, calls_per_minute=3)

    async def five() -> list[float]:
        starts = []
        for _ in range(5):
            await pacer.acquire(clock.sleep)
            starts.append(clock.now - 1000.0)
        return starts

    assert asyncio.run(five()) == [0.0, 0.0, 0.0, 60.0, 60.0]


class TimedModel(FakeChatModel):
    """Records when each call reached the model, on the fake clock."""

    def __init__(self, script: list[FakeStep], clock: FakeClock) -> None:
        super().__init__(script)
        self.clock = clock
        self.called_at: list[float] = []

    async def complete(self, request: ChatRequest) -> ChatReply:
        self.called_at.append(self.clock.now - 1000.0)
        return await super().complete(request)


def test_five_reviewers_in_parallel_share_one_window() -> None:
    clock = FakeClock()
    model = TimedModel([reply_json({"value": n}) for n in range(5)], clock)
    rt = Runtime(model=model, sleep=clock.sleep, clock=clock)
    rt.pacer = Pacer(clock=clock, calls_per_minute=2)

    async def board() -> None:
        await asyncio.gather(*(run_agent(AGENT, "s", "u", Answer, runtime=rt) for _ in range(5)))

    asyncio.run(board())
    assert sorted(model.called_at) == [0.0, 0.0, 60.0, 60.0, 120.0]


def test_the_stages_of_a_run_share_its_pacer() -> None:
    clock = FakeClock()
    assert pacer_for("run-1", clock) is pacer_for("run-1", clock)
    assert pacer_for("run-1", clock) is not pacer_for("run-2", clock)


# --- 3. A streak of rate limits pauses every new call of the run ---


def test_a_rate_limit_streak_pauses_new_calls_for_a_few_seconds() -> None:
    clock = FakeClock()
    pacer = Pacer(clock=clock, calls_per_minute=100)
    for _ in range(config.RATE_LIMIT_STREAK - 1):
        pacer.rate_limited()
    assert pacer.wait_needed() == 0
    pacer.rate_limited()
    assert pacer.wait_needed() == config.RATE_LIMIT_PAUSE_S
    asyncio.run(pacer.acquire(clock.sleep))
    assert clock.waits == [config.RATE_LIMIT_PAUSE_S]
    pacer.answered()
    assert pacer.rate_limit_streak == 0


def test_rate_limits_from_different_steps_share_the_streak() -> None:
    clock = FakeClock()
    rt = runtime([fail("rate_limit", 1.0)] * 3 + [reply_json({"value": 1})] * 3, clock)
    rt.pacer = Pacer(clock=clock, calls_per_minute=100)

    async def three() -> None:
        await asyncio.gather(*(run_agent(AGENT, "s", "u", Answer, runtime=rt) for _ in range(3)))

    asyncio.run(three())
    assert config.RATE_LIMIT_PAUSE_S in clock.waits


# --- 4. A cap on model calls per run ---


def test_the_run_call_cap_stops_the_run() -> None:
    rt = runtime([reply_json({"value": 1})] * 2)
    rt.calls_before = config.MODEL_MAX_CALLS_PER_RUN - 1
    assert ask(rt).answer == Answer(value=1)  # type: ignore[attr-defined]
    with pytest.raises(CallCapReached) as raised:
        ask(rt)
    assert raised.value.message == (
        "This run reached its limit of model calls. The run so far is kept."
    )


# --- 2. The request deadline: no request runs past REQUEST_DEADLINE_S ---


class SlowModel(FakeChatModel):
    """Every call uses its whole timeout, then answers with something unusable."""

    def __init__(self, clock: FakeClock) -> None:
        super().__init__([])
        self.clock = clock
        self.timeouts: list[float] = []

    async def complete(self, request: ChatRequest) -> ChatReply:
        self.requests.append(request)
        self.timeouts.append(request.timeout_s)
        self.clock.now += request.timeout_s
        return reply_text("not json")


def test_no_request_runs_past_the_deadline() -> None:
    clock = FakeClock()
    model = SlowModel(clock)
    rt = Runtime(model=model, sleep=clock.sleep, clock=clock, started_at=900.0)  # 100 s in
    step = asyncio.run(run_agent(AGENT, "s", "u", Answer, runtime=rt)).step
    # 60 s, 60 s, then only the 20 s left; no call starts with less than MIN_CALL_S left.
    assert model.timeouts == [config.LLM_TIMEOUT_S, config.LLM_TIMEOUT_S, 20.0]
    assert clock.now - 900.0 == config.REQUEST_DEADLINE_S
    assert step.status == "failed" and step.error.startswith("deadline:")
