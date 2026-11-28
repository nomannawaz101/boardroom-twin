"""Step record: what one agent did. The screens and the run timeline are drawn from these."""

from typing import Any, Literal

from pydantic import BaseModel

from config import Tier

StepStatus = Literal["ok", "retried", "skipped", "failed", "not_reviewed"]
StepFlag = Literal[
    "retried",
    "fallback_fast",
    "fixed_order",
    "skipped",
    "partial",
    "not_reviewed",
    "extra_requirements_pass",
]


class ToolCallRecord(BaseModel):
    tool: str
    input: dict[str, Any]
    result: dict[str, Any]
    ok: bool
    ms: int


class StepRecord(BaseModel):
    agent: str
    label: str
    tier: Tier  # the tier that answered: the fast tier after a fallback
    model: str  # the model that answered, as the service reported it
    badge: str = ""  # what the card shows: "Sonnet"/"Haiku" for those families, else the model
    stage: int
    start_ms: int
    duration_ms: int
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    tool_calls: list[ToolCallRecord] = []
    flags: list[StepFlag] = []
    handoff_in: str = ""
    handoff_out: str = ""
    summary: str = ""
    status: StepStatus = "ok"
    # Why the step failed or fell back: an error class and a short code-written message. Never
    # a reply, a key or any secret.
    error: str | None = None
    attempts: int = 0  # model calls made, every retry included
    rate_limit_waits: int = 0  # waits after a per-minute rate limit
    validation_retries: int = 0  # retries of an answer that failed its check or was cut off
    # Why those answers failed: field paths and rule messages, never the reply's text.
    validation_errors: list[str] = []
