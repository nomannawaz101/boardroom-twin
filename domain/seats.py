"""Seat registry (plan section 4.1). A new seat is one data entry here, not new code."""

from dataclasses import dataclass
from typing import Literal

SeatKind = Literal["scoring", "gate"]
# Which board flag decides whether the seat joins; the composer (Phase 2) applies the rule.
JoinRule = Literal["always", "existing_systems", "contract", "personal_data"]


@dataclass(frozen=True)
class Criterion:
    id: str
    label: str
    weight: float


@dataclass(frozen=True)
class ChecklistItem:
    id: str
    label: str
    must: bool
    fix_hint: str = ""  # what to do, written by code: the text and hint of a gate-made objection


@dataclass(frozen=True)
class SeatSpec:
    id: str
    kind: SeatKind
    title: str
    join_rule: JoinRule
    criteria: tuple[Criterion, ...] = ()
    needed_score: float | None = None
    checklist: tuple[ChecklistItem, ...] = ()
    lens: str = ""  # what this buyer cares about, in their own terms; fills the seat prompt


SEATS: tuple[SeatSpec, ...] = (
    SeatSpec(
        id="cfo",
        lens=(
            "You own the budget. You want a clear cost, value for the money, and a fit "
            "with this year's budget."
        ),
        kind="scoring",
        title="CFO",
        join_rule="always",
        needed_score=7.0,
        criteria=(
            Criterion("cost_clarity", "Cost clarity", 0.40),
            Criterion("value", "Value", 0.35),
            Criterion("budget_fit", "Budget fit", 0.25),
        ),
    ),
    SeatSpec(
        id="vp_director",
        lens=(
            "You own the business outcome. You want a real benefit for customers, "
            "sensible timing for your teams, and little disruption to daily work."
        ),
        kind="scoring",
        title="VP or Director",  # replaced per brief by the composer, e.g. "VP, Claims Operations"
        join_rule="always",
        needed_score=7.0,
        criteria=(
            Criterion("customer_benefit", "Customer benefit", 0.40),
            Criterion("timing", "Timing", 0.35),
            Criterion("disruption", "Disruption", 0.25),
        ),
    ),
    SeatSpec(
        id="enterprise_architect",
        lens=(
            "You own the client's systems. You want a fit with the systems already "
            "running, a risk and recovery plan, and something your team can maintain."
        ),
        kind="scoring",
        title="Enterprise Architect",
        join_rule="existing_systems",
        needed_score=8.0,
        criteria=(
            Criterion("system_fit", "Fit with our systems", 0.40),
            Criterion("risk_recovery", "Risk and recovery plan", 0.35),
            Criterion("maintainability", "Maintainability", 0.25),
        ),
    ),
    SeatSpec(
        id="procurement",
        lens=(
            "You own the contract. You check that the pricing model is stated, that "
            "change control exists, and that acceptance and payment terms are clear."
        ),
        kind="gate",
        title="Procurement & Contracts",
        join_rule="contract",
        checklist=(
            ChecklistItem(
                "pricing_model",
                "Pricing model stated",
                must=True,
                fix_hint="State the pricing model",
            ),
            ChecklistItem(
                "change_control",
                "Change control",
                must=True,
                fix_hint="State how scope changes are handled",
            ),
            ChecklistItem(
                "acceptance_payment",
                "Acceptance and payment terms",
                must=False,
                fix_hint="State acceptance criteria and payment milestones",
            ),
        ),
    ),
    SeatSpec(
        id="security",
        lens=(
            "You own data protection. You check how personal data is protected, who can "
            "access what, and whether the work fits the client's data rules."
        ),
        kind="gate",
        title="Security Officer",
        join_rule="personal_data",
        checklist=(
            ChecklistItem(
                "data_protection",
                "Data protection",
                must=True,
                fix_hint="State how personal data is protected",
            ),
            ChecklistItem(
                "access_control",
                "Access control",
                must=True,
                fix_hint="State who can access which systems",
            ),
            ChecklistItem(
                "data_rules_fit",
                "Fit with the client's data rules",
                must=False,
                fix_hint="Confirm which data rules apply and how the work meets them",
            ),
        ),
    ),
)

SEATS_BY_ID: dict[str, SeatSpec] = {s.id: s for s in SEATS}


# Each checklist line's code-written fix: the text and hint of an objection a gate raises on it.
FIX_HINTS: dict[str, str] = {
    item.id: item.fix_hint for seat in SEATS for item in seat.checklist if item.fix_hint
}
