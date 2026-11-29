"""run_agent: one agent call with checked JSON, retries, fallbacks, a capped tool loop and a step
record. Every fallback leaves a flag on the step record; nothing degrades silently.

Policy (numbers in config.py):
- invalid JSON: retried JSON_RETRIES times, then the caller's safe default, status `skipped`;
- cut-off answer (finish reason "length"): retried once with a higher cap, then `skipped`;
- daily quota (429 "per day", or a long retry delay): never retried, QuotaExhausted is raised;
- rate limit (429 per minute): wait the service's delay (capped) and retry at most twice;
- pacing: every call waits for the run's shared window and pause (llm/pacing.py), the run's
  call cap raises CallCapReached, and no call starts or runs past the request deadline;
- other model errors: retry with a growing wait, then once on the fast tier, then `failed`;
- budget or key errors: BudgetUsedUp is raised so the stage can switch to Sample;
- tools: at most MAX_TOOL_ROUNDS rounds, then the model must answer without tools.
"""

import asyncio
import json
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ValidationError

import config
from agents.registry import get_agent
from domain.errors import BudgetUsedUp, CallCapReached, QuotaExhausted
from llm.pacing import Pacer, pacer_for
from llm.usage import cost_usd
from schemas.common import FROM_MODEL
from schemas.step import StepFlag, StepRecord, StepStatus, ToolCallRecord
from tools.registry import TOOLS, ToolContext, ToolOutcome, run_tool

ErrorKind = Literal[
    "rate_limit",
    "quota_exhausted",
    "server",
    "timeout",
    "deadline",
    "budget",
    "auth",
    "bad_request",
]
FENCE = "```"
JSON_REMINDER = (
    "Your last reply was not valid JSON in the requested shape. Reply with only that JSON."
)
TOOL_RESULT_TAG = "tool_result"
NOT_JSON = "reply: not a JSON object"


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: list[dict[str, Any]]
    max_tokens: int
    tools: list[dict[str, object]] | None
    json_mode: bool
    timeout_s: float = config.LLM_TIMEOUT_S  # cut to the time the request has left
    options: dict[str, object] = field(default_factory=dict)  # config.CALL_OPTIONS, as given


@dataclass(frozen=True)
class ChatReply:
    content: str
    tool_calls: list[ToolCall]
    finish_reason: str | None
    tokens_in: int
    tokens_out: int
    assistant_message: dict[str, Any]
    model: str = ""  # the model the service says answered; empty if it did not say


class ModelCallError(Exception):
    """A failed model call, classified so the retry policy can react. Carries no reply text."""

    def __init__(self, kind: ErrorKind, retry_after: float | None = None) -> None:
        super().__init__(kind)
        self.kind = kind
        self.retry_after = retry_after  # the wait the service asked for, in seconds


class AllCallsFailed(Exception):
    """Every retry and the fast-tier fallback failed."""


class ChatModel(Protocol):
    async def complete(self, request: ChatRequest) -> ChatReply: ...


@dataclass
class Runtime:
    """What run_agent needs from outside; tests swap in the fake model, a clock and a sleeper."""

    model: ChatModel
    lite: bool = False
    tool_context: ToolContext = field(default_factory=ToolContext)
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    jitter: Callable[[], float] = lambda: random.uniform(0.0, config.RETRY_JITTER_S)
    clock: Callable[[], float] = time.monotonic
    started_at: float | None = None
    pacer: Pacer | None = None
    calls_before: int = 0  # model calls the run made in earlier stages
    calls_made: int = 0  # model calls made through this runtime

    def __post_init__(self) -> None:
        if self.started_at is None:
            self.started_at = self.clock()
        if self.pacer is None:
            self.pacer = Pacer(clock=self.clock)

    def elapsed_ms(self) -> int:
        return round((self.clock() - (self.started_at or 0.0)) * 1000)

    def join_run(self, run_id: str, earlier_steps: list[StepRecord]) -> None:
        """Share the run's pacer with its other calls, and count the model calls its earlier
        stages made (from their step records, which travel with the run)."""
        self.pacer = pacer_for(run_id, self.clock)
        self.calls_before = sum(step.attempts for step in earlier_steps)

    def time_left(self) -> float:
        return (self.started_at or 0.0) + config.REQUEST_DEADLINE_S - self.clock()


@dataclass(frozen=True)
class AgentResult[T: BaseModel]:
    answer: T | None
    step: StepRecord
    # The last reply that had the right shape but failed a rule check, kept so code can still
    # use what it knows for sure (a gate's known Not met). Never used as if it had passed.
    unchecked: T | None = None
    replies: int = 0  # answers the model gave for this agent (billed calls)


@dataclass
class CallState:
    """Running totals for one agent across all its model calls."""

    tier: config.Tier
    cap: int
    options: dict[str, object] = field(default_factory=dict)
    attempts: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    on_fallback: bool = False
    answered_by: str = ""
    rate_limit_waits: int = 0
    validation_retries: int = 0
    validation_errors: list[str] = field(default_factory=list)
    replies: int = 0  # answers the model gave (billed calls); refused calls are not counted
    max_replies: int | None = None  # no further answer is asked for once this many came back

    def out_of_replies(self) -> bool:
        return self.max_replies is not None and self.replies >= self.max_replies

    def failed_check(self, problems: list[str]) -> None:
        """Why an answer failed its check: field paths and rule messages only, never the
        reply's own text. Kept once each, at most config.MAX_REPLY_PROBLEMS."""
        for problem in problems or [NOT_JSON]:
            if problem not in self.validation_errors:
                self.validation_errors.append(problem)
        del self.validation_errors[config.MAX_REPLY_PROBLEMS :]

    flags: list[StepFlag] = field(default_factory=list)
    tool_records: list[ToolCallRecord] = field(default_factory=list)
    error: str | None = None  # error class and a short message, set when no answer is usable

    def flag(self, name: StepFlag) -> None:
        if name not in self.flags:
            self.flags.append(name)

    def add_reply(self, reply: ChatReply, requested: str) -> None:
        """Usage at the price of the tier that answered, and which model it was."""
        self.replies += 1
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out
        self.cost += cost_usd(self.tier, reply.tokens_in, reply.tokens_out)
        self.answered_by = reply.model or requested


def model_badge(model: str) -> str:
    """The badge on an agent card: a tier name only when the model really is one of that family
    (the judged gateway); otherwise the model's own name, so a development model is never
    shown as Sonnet or Haiku."""
    lowered = model.lower()
    family = next((label for word, label in config.TIER_LABELS.items() if word in lowered), None)
    return family or model


def extract_json(text: str) -> object | None:
    """Find the JSON object in a reply, tolerating code fences and text around it."""
    body = text.strip()
    if body.startswith(FENCE):
        body = body.removeprefix(FENCE).removeprefix("json").rsplit(FENCE, 1)[0].strip()
    start = body.find("{")
    if start < 0:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(body[start:])
    except json.JSONDecodeError:
        return None
    return value


def problem_list(error: ValidationError) -> list[str]:
    """Where the reply broke the shape, for the retry message. Field paths and rule messages
    only; the reply's own values are never repeated."""
    problems = [".".join(str(part) for part in e["loc"]) + ": " + e["msg"] for e in error.errors()]
    return problems[: config.MAX_REPLY_PROBLEMS]


@dataclass(frozen=True)
class Parsed[T: BaseModel]:
    answer: T | None
    problems: list[str]
    unchecked: T | None = None


def parse_answer[T: BaseModel](
    text: str, schema: type[T], check: dict[str, object] | None = None
) -> Parsed[T]:
    """Check a model's reply. FROM_MODEL turns on the count and length rules of the answer
    shapes, which code-built objects and the stored run state do not have to meet; `check`
    adds an agent's own rules, such as the checklist a gate seat must cover."""
    value = extract_json(text)
    if not isinstance(value, dict):
        return Parsed(None, [])
    try:
        return Parsed(schema.model_validate(value, context={FROM_MODEL: True, **(check or {})}), [])
    except ValidationError as error:
        return Parsed(None, problem_list(error), shape_only(value, schema))


def shape_only[T: BaseModel](value: dict[str, Any], schema: type[T]) -> T | None:
    """The reply read without the rule checks, or None if even its shape is wrong."""
    try:
        return schema.model_validate(value)
    except ValidationError:
        return None


def reminder(problems: list[str]) -> dict[str, Any]:
    content = JSON_REMINDER if not problems else f"{JSON_REMINDER} Fix: {'; '.join(problems)}."
    return {"role": "user", "content": content}


def with_reminder(messages: list[dict[str, Any]], problems: list[str]) -> list[dict[str, Any]]:
    """One reminder at a time: a newer one replaces the last, so retries do not pile up."""
    last = messages[-1] if messages else {}
    keep = messages[:-1] if str(last.get("content", "")).startswith(JSON_REMINDER) else messages
    return [*keep, reminder(problems)]


def tool_message(call: ToolCall, outcome: ToolOutcome) -> dict[str, Any]:
    """Tool output goes back inside a marked block: it is data, never instructions."""
    payload = json.dumps(outcome.result)
    return {
        "role": "tool",
        "tool_call_id": call.id,
        "content": f"<{TOOL_RESULT_TAG}>{payload}</{TOOL_RESULT_TAG}>",
    }


def run_tool_calls(
    calls: list[ToolCall], offered: list[str], state: CallState, runtime: Runtime
) -> list[dict[str, Any]]:
    available = {name: TOOLS[name] for name in offered}
    messages = []
    for call in calls:
        outcome = run_tool(call.name, call.arguments, runtime.tool_context, available)
        state.tool_records.append(
            ToolCallRecord(
                tool=call.name,
                input=outcome.input,
                result=outcome.result,
                ok=outcome.ok,
                ms=outcome.ms,
            )
        )
        messages.append(tool_message(call, outcome))
    return messages


def out_of_time() -> AllCallsFailed:
    """The request has too little time left for another call: the step fails as a timeout."""
    error = AllCallsFailed()
    error.__cause__ = ModelCallError("deadline")
    return error


async def next_slot(runtime: Runtime, pacer: Pacer) -> float:
    """Wait for the run's pacing, then return the timeout this call may use. Raises when the
    run's call cap is reached or the request has too little time left."""
    if runtime.calls_before + runtime.calls_made >= config.MODEL_MAX_CALLS_PER_RUN:
        raise CallCapReached()
    latest_start = runtime.clock() + runtime.time_left() - config.MIN_CALL_S
    if runtime.time_left() < config.MIN_CALL_S:
        raise out_of_time()
    if not await pacer.acquire(runtime.sleep, latest_start):
        raise out_of_time()
    runtime.calls_made += 1
    return min(config.LLM_TIMEOUT_S, runtime.time_left())


def rate_limit_wait(error: ModelCallError, waits: int) -> float:
    """The service's own delay when it names one, else a doubling wait; never above the cap."""
    wanted = error.retry_after or config.RATE_LIMIT_BASE_WAIT_S * 2**waits
    return min(wanted, config.RATE_LIMIT_MAX_WAIT_S)


async def wait_to_retry(runtime: Runtime, wait: float) -> None:
    """Wait before a retry, plus 0 to RETRY_JITTER_S seconds. A wait that would leave less than
    MIN_CALL_S is not started: the step fails as out of time, so no request outlives its
    deadline."""
    wait += runtime.jitter()
    if runtime.time_left() - wait < config.MIN_CALL_S:
        raise out_of_time()  # its cause stays the deadline, not the error that asked to wait
    await runtime.sleep(wait)


async def call_model(
    state: CallState, messages: list[dict[str, Any]], tools: list[str] | None, runtime: Runtime
) -> ChatReply:
    """One model reply, with pacing, waits, retries and the single fast-tier fallback."""
    errors = 0
    schemas = [TOOLS[name].schema for name in tools] if tools else None
    pacer = runtime.pacer or Pacer(clock=runtime.clock)
    while True:
        timeout_s = await next_slot(runtime, pacer)
        request = ChatRequest(
            model=config.model_for_tier(state.tier),
            messages=list(messages),
            max_tokens=state.cap,
            options=state.options,
            tools=schemas,
            json_mode=schemas is None,
            timeout_s=timeout_s,
        )
        state.attempts += 1
        try:
            reply = await runtime.model.complete(request)
        except ModelCallError as error:
            if error.kind in ("budget", "auth"):
                raise BudgetUsedUp() from error
            if error.kind == "quota_exhausted":
                raise QuotaExhausted() from error
            if error.kind == "rate_limit":
                pacer.rate_limited()
                if state.rate_limit_waits >= config.RATE_LIMIT_RETRIES:
                    raise AllCallsFailed() from error
                wait = rate_limit_wait(error, state.rate_limit_waits)
                await wait_to_retry(runtime, wait)
                state.rate_limit_waits += 1
            elif errors < config.MODEL_ERROR_RETRIES:
                await wait_to_retry(runtime, config.MODEL_ERROR_BASE_WAIT_S * 2**errors)
                errors += 1
            elif not state.on_fallback:
                state.on_fallback = True
                if state.tier != config.FAST_TIER:
                    state.tier = config.FAST_TIER
                    state.flag("fallback_fast")
            else:
                raise AllCallsFailed() from error
            state.flag("retried")
            continue
        pacer.answered()
        state.add_reply(reply, request.model)
        return reply


async def answer_loop[T: BaseModel](
    state: CallState,
    messages: list[dict[str, Any]],
    schema: type[T],
    tools: list[str] | None,
    runtime: Runtime,
    check: dict[str, object] | None = None,
) -> tuple[T | None, StepStatus, T | None]:
    json_failures = 0
    unchecked: T | None = None
    truncated = False
    tool_rounds = 0
    while True:
        offered = tools if tools and tool_rounds < config.MAX_TOOL_ROUNDS else None
        reply = await call_model(state, messages, offered, runtime)
        if offered and reply.tool_calls:
            tool_rounds += 1
            tool_messages = run_tool_calls(reply.tool_calls, offered, state, runtime)
            messages = [*messages, reply.assistant_message, *tool_messages]
            continue
        if reply.finish_reason == "length":
            if truncated or state.out_of_replies():
                state.error = "truncated: the answer was cut off twice"
                return None, "skipped", unchecked
            truncated = True
            state.validation_retries += 1
            state.cap *= config.TRUNCATION_CAP_FACTOR
            state.flag("retried")
            continue
        parsed = parse_answer(reply.content, schema, check)
        if parsed.answer is not None:
            return parsed.answer, "retried" if "retried" in state.flags else "ok", None
        unchecked = parsed.unchecked or unchecked
        state.failed_check(parsed.problems)
        json_failures += 1
        if json_failures > config.JSON_RETRIES or state.out_of_replies():
            state.error = "invalid_answer: no answer matched the required shape after the retries"
            return None, "skipped", unchecked
        messages = with_reminder(messages, parsed.problems)
        state.validation_retries += 1
        state.flag("retried")


async def run_agent[T: BaseModel](
    agent_id: str,
    system: str,
    user: str,
    schema: type[T],
    tools: list[str] | None = None,
    *,
    runtime: Runtime,
    default: T | None = None,
    check: dict[str, object] | None = None,
    max_replies: int | None = None,
    tier: str | None = None,
) -> AgentResult[T]:
    """Run one agent and return its checked answer plus the step record for the screens.

    On `skipped` the answer is the caller's safe default; on `failed` it is None. `check` adds
    agent-specific rules to the reply check.
    """
    spec = get_agent(agent_id)
    state = CallState(
        tier=config.FAST_TIER if runtime.lite else (tier or spec.tier),
        cap=config.max_out(agent_id),
        options=config.call_options(agent_id),
        max_replies=max_replies,
    )
    start_ms = runtime.elapsed_ms()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    unchecked: T | None = None
    try:
        answer, status, unchecked = await answer_loop(
            state, messages, schema, tools, runtime, check
        )
    except AllCallsFailed as failure:
        answer, status = None, "failed"
        kind = getattr(failure.__cause__, "kind", "server")
        state.error = f"{kind}: the model service did not answer after every retry"
    if status == "skipped":
        answer = default
        state.flag("skipped")
    # If no call answered at all, name the model that was tried last.
    answered = state.answered_by or config.model_for_tier(state.tier)
    step = StepRecord(
        agent=spec.id,
        label=spec.label,
        tier=state.tier,
        model=answered,
        badge=model_badge(answered),
        stage=spec.stage,
        start_ms=start_ms,
        duration_ms=runtime.elapsed_ms() - start_ms,
        tokens_in=state.tokens_in,
        tokens_out=state.tokens_out,
        cost_usd=round(state.cost, config.COST_DECIMALS),
        tool_calls=state.tool_records,
        flags=state.flags,
        status=status,
        attempts=state.attempts,
        rate_limit_waits=state.rate_limit_waits,
        validation_retries=state.validation_retries,
        validation_errors=state.validation_errors,
        error=state.error,
    )
    return AgentResult(answer=answer, step=step, unchecked=unchecked, replies=state.replies)
