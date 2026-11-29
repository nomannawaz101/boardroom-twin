"""Run state held by the browser (plan section 7.2). It never holds a key or a passcode.

The verdict is stored as its code; the report recomputes it from the rounds (section 4.7).
"""

from typing import Literal

from pydantic import BaseModel

from config import RunMode
from schemas.answers import RiskAnalystAnswer, SolutionArchitectAnswer
from schemas.board import BoardPlan, BoardRound
from schemas.case_file import BoardFlags, CaseFile
from schemas.claims import Claim
from schemas.cost import CostEstimate
from schemas.revision import BidRound, BriefCheck, StopDecision
from schemas.step import StepRecord
from schemas.timeline import Schedule


class HistoryEntry(BaseModel):
    round: int
    state: Literal["resolved", "partly", "open"]


class TrackerItem(BaseModel):
    """One objection (O items: the proposal can fix) or condition (C items: only the client)."""

    id: str
    seat: str
    kind: Literal["O", "C"]
    severity: Literal["blocker", "condition"] = "blocker"
    item_id: str | None = None
    claim_ids: list[str] = []
    text: str
    resolve_hint: str = ""  # what the seat says would resolve it; the Bid Manager reads this
    must: bool = False  # from a must-have gate checklist line
    decision: bool = False  # asks to change our commercial terms: a Lumen Works decision
    # What the decision is about: the commercial model, the dates, or another locked fact.
    decision_kind: Literal["pricing", "schedule", "locked"] | None = None
    decision_title: str = ""  # code-written, such as "Decide about the total cost"
    also_raised_by: list[str] = []  # other seats that raised the same objection
    options: list[str] = []  # a pricing decision's options, written by code from the estimate
    quote: str = ""  # a gate seat's own reason, kept as the quote under the code-written text
    status: Literal["open", "fixed"] = "open"
    answered_in: list[int] = []  # Bid Manager rounds that answered it ("answered", never "fixed")
    raised_round: int
    history: list[HistoryEntry] = []


class RunState(BaseModel):
    # With signing on, the page sends only `seal` (the token) and the server reads every other
    # field from it, so these three may be left out of a request.
    run_id: str = ""
    mode: RunMode = "auto"
    brief: str = ""
    case_file: CaseFile | None = None
    flags: BoardFlags | None = None
    board_plan: BoardPlan | None = None
    design: SolutionArchitectAnswer | None = None
    estimate: CostEstimate | None = None
    schedule: Schedule | None = None
    risks: RiskAnalystAnswer | None = None
    claims: list[Claim] = []
    draft_no: int = 0
    rounds: list[BoardRound] = []
    revisions: list[BidRound] = []
    stop: StopDecision | None = None
    tracker: list[TrackerItem] = []
    verdict: str | None = None
    steps: list[StepRecord] = []
    # The latest Brief check, and every change it made (fixed rules, no model).
    brief_checks: list[BriefCheck] = []
    brief_changes: list[str] = []
    # Signing (plan G16): the stage this state was sealed after, the format version and the
    # token (domain/sealing.py). Written by the server only; the browser sends the token back.
    stage: Literal["discover", "draft", "board", "revise"] | None = None
    state_version: int = 2
    seal: str = ""
