"""JSON answer of each agent (plan sections 4.3 and 7.2). Unknown keys are ignored, lists capped.

Models never return a total, a vote, a cost or a verdict: code computes those.
"""

from datetime import date
from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

import config
from schemas.claims import ASSUMPTION_PREFIX, DraftClaim, Section
from schemas.common import (
    REQUIRED_ITEMS,
    at_least,
    at_least_from,
    capped,
    capped_from,
    from_model,
    match_key,
    max_words,
    none_if_not_in,
)

Short = capped(config.LIST_CAP_SHORT)
# Check-context keys for limits that depend on the run (the requirement count).
MAX_PARTS = "max_parts"
MIN_CLAIMS = "min_claims"
MAX_CLAIMS = "max_claims"
Medium = capped(config.LIST_CAP_MEDIUM)
Long = capped(config.LIST_CAP_LONG)


class Part(BaseModel):
    name: str
    purpose: str


class Integration(BaseModel):
    system: str
    how: str
    read_only: bool | None = None  # true only when the brief says so; otherwise unset


class DesignPhase(BaseModel):
    no: int
    name: str
    scope: Annotated[list[str], Medium] = []


class SolutionArchitectAnswer(BaseModel):
    parts: Annotated[
        list[Part], capped_from(MAX_PARTS, config.SA_PARTS_MANY), at_least(config.SA_PARTS[0])
    ] = []
    integrations: Annotated[list[Integration], Medium] = []
    phases: Annotated[
        list[DesignPhase], capped(config.SA_PHASES[1]), at_least(config.SA_PHASES[0])
    ] = []
    out_of_scope: Annotated[list[str], Medium] = []


class EffortPhase(BaseModel):
    no: int
    engineers: int = Field(ge=1)
    weeks: float = Field(gt=0)


class DeliveryManagerAnswer(BaseModel):
    phases: Annotated[list[EffortPhase], Short, at_least(config.DM_MIN_PHASES)] = []
    day_rate: float | None = None
    start: date | None = None
    notes: str = ""


class Risk(BaseModel):
    """One delivery risk and what Lumen Works does about it, with the requirement ids behind it."""

    text: Annotated[str, max_words(config.CLAIM_MAX_WORDS)]
    covers: list[str] = []


class ComplianceNote(BaseModel):
    text: Annotated[str, max_words(config.CLAIM_MAX_WORDS)]


class RiskAnalystAnswer(BaseModel):
    risks: Annotated[list[Risk], capped(config.RISK_MAX)] = []
    compliance: Annotated[list[ComplianceNote], capped(config.COMPLIANCE_MAX)] = []


class ProposalManagerAnswer(BaseModel):
    claims: Annotated[
        list[DraftClaim],
        capped_from(MAX_CLAIMS, config.PM_MIN_CLAIMS_RANGE[1] + config.PM_CLAIMS_HEADROOM),
        at_least_from(MIN_CLAIMS, config.PM_TARGET_CLAIMS[0]),
    ] = []


class Change(BaseModel):
    objection_id: str
    action: Literal["replace", "remove", "add", "assume"]
    claim_id: str | None = None
    text: str = ""
    # For "add": the section the new statement belongs in. An unknown name counts as none.
    section: Annotated[Section | None, none_if_not_in(get_args(Section))] = None

    @field_validator("text")
    @classmethod
    def short_sentence(cls, text: str, info: ValidationInfo) -> str:
        """Appendix A: one sentence of at most 20 words; "Confirm with the client:" is free."""
        words = len(text.removeprefix(ASSUMPTION_PREFIX).split())
        if from_model(info) and words > config.CLAIM_MAX_WORDS:
            raise ValueError(f"must be at most {config.CLAIM_MAX_WORDS} words")
        return text

    @model_validator(mode="after")
    def allowed_action(self, info: ValidationInfo) -> "Change":
        """A model's change must use an action its objection kind allows (config.ALLOWED_ACTIONS):
        an objection whose id starts with C only "assume"."""
        allowed = config.ALLOWED_ACTIONS.get(self.objection_id[:1].upper())
        if from_model(info) and allowed and self.action not in allowed:
            words = " or ".join(f'"{a}"' for a in allowed)
            raise ValueError(f"the action for {self.objection_id} must be {words}")
        return self


class BidManagerAnswer(BaseModel):
    changes: Annotated[list[Change], Long] = []


class ClaimCheck(BaseModel):
    claim_id: str
    result: Literal["supported", "not_in_brief", "unsupported_detail"]
    note: str = ""


class QaReviewerAnswer(BaseModel):
    checks: Annotated[list[ClaimCheck], Long] = []


class PresalesLeadAnswer(BaseModel):
    questions: Annotated[list[str], Short] = []
    next_steps: Annotated[list[str], Short] = []


class ScreenPart(BaseModel):
    type: Literal["header", "input", "stepper", "cards", "table", "note"]
    props: dict[str, Any] = {}
    scope_item: str = ""


class UxDesignerAnswer(BaseModel):
    title: str
    parts: Annotated[list[ScreenPart], Medium] = []


# --- Board seats ---


class PreviousState(BaseModel):
    id: str
    state: Literal["resolved", "partly", "open"]


class Rating(BaseModel):
    criterion: str
    rating: float  # clamped to 0..10 by code, never trusted as given
    reason: str = ""


class ScoringObjection(BaseModel):
    claim_id: str | None = None
    text: str
    severity: Literal["blocker", "condition"] = "blocker"
    needs_client: bool = False
    resolve_hint: str = ""


class ScoringSeatAnswer(BaseModel):
    ratings: Annotated[list[Rating], Short] = []
    objections: Annotated[list[ScoringObjection], capped(config.SEAT_MAX_OBJECTIONS)] = []
    condition: str | None = None
    quote: str = ""
    previous: Annotated[list[PreviousState], Long] = []


class ChecklistAnswer(BaseModel):
    id: str
    status: Literal["met", "partly", "not_met"]
    reason: str = ""


class GateObjection(BaseModel):
    item_id: str
    text: str
    needs_client: bool = False
    resolve_hint: str = ""


class GateSeatAnswer(BaseModel):
    items: Annotated[list[ChecklistAnswer], Short] = []
    objections: Annotated[list[GateObjection], capped(config.SEAT_MAX_OBJECTIONS)] = []
    quote: str = ""
    previous: Annotated[list[PreviousState], Long] = []

    @model_validator(mode="after")
    def covers_the_checklist(self, info: ValidationInfo) -> "GateSeatAnswer":
        """A reply that leaves out a checklist item fails its check, so the seat is retried.
        A forgotten line must never become a gate outcome. The checklist comes from run_agent
        as a list of accepted keys (id and label) per item."""
        required: list[list[str]] = (info.context or {}).get(REQUIRED_ITEMS) or []
        if not from_model(info) or not required:
            return self
        answered = {match_key(item.id) for item in self.items}
        missing = [keys[0] for keys in required if not answered.intersection(keys)]
        if missing:
            raise ValueError(f"answer every checklist item; missing: {', '.join(missing)}")
        return self
