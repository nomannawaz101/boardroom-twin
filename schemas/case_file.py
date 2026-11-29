"""The Business Analyst's case file, including `is_brief` and the five board flags."""

from datetime import date
from typing import Annotated, Literal, get_args

from pydantic import BaseModel

import config
from schemas.common import capped, none_if_not_in

ContractType = Literal["fixed", "tm", "other", "none"]
# A contract type the brief really states. "none" ("no vendor contract"), unknown, n/a, null and
# empty all mean the brief states no commercial basis, so nothing about one is written.
STATED_CONTRACT_TYPES = ("fixed", "tm", "other")


def stated_contract_type(value: object) -> str | None:
    """The one place a contract type is read for the commercial basis: a stated value, or None."""
    text = str(value or "").strip().lower()
    return text if text in STATED_CONTRACT_TYPES else None


Seniority = Literal["large", "small"]


class BoardFlags(BaseModel):
    """null means unclear, and an unclear flag makes the seat join (plan section 4.2)."""

    personal_data: bool | None = None
    existing_systems: bool | None = None
    contract_type: Annotated[ContractType | None, none_if_not_in(get_args(ContractType))] = None
    function: str | None = None
    seniority: Annotated[Seniority | None, none_if_not_in(get_args(Seniority))] = None
    # Flags code set because the answer left them unclear; written by code, never the model.
    assumed: list[str] = []


# The flags the Business Analyst sets (`assumed` is code's own record, not a flag).
FLAG_NAMES = ("personal_data", "existing_systems", "contract_type", "function", "seniority")


class Signal(BaseModel):
    text: str
    quote: str


RequirementKind = Literal["goal", "constraint", "deadline", "risk", "later_phase"]


class Requirement(BaseModel):
    """Something the brief asks for or rules out, with its exact words. Code assigns the id."""

    id: str = ""
    text: str
    kind: Annotated[RequirementKind | None, none_if_not_in(get_args(RequirementKind))] = (
        "constraint"
    )
    quote: str


class NamedSystem(BaseModel):
    """A system the brief names, with its exact words."""

    name: str
    quote: str


class Rate(BaseModel):
    amount: float
    currency: str = "USD"
    unit: str = "engineer-day"


class Team(BaseModel):
    engineers: int
    weeks: float


class RequirementsAnswer(BaseModel):
    """The focused extra pass: only the brief's requirements and named systems."""

    requirements: Annotated[list[Requirement], capped(config.MAX_REQUIREMENTS)] = []
    systems: Annotated[list[NamedSystem], capped(config.LIST_CAP_MEDIUM)] = []


class CaseFile(BaseModel):
    client: str = ""
    country: str = ""
    # Where code took the client and the country from (domain/brief_facts.py): the form, the
    # brief, or neither ("assumed"). Set by code after the analyst answers.
    client_source: Literal["form", "brief", "assumed"] = "assumed"
    country_source: Literal["form", "brief", "assumed"] = "assumed"
    # The country the brief itself names (code only), even when the user chose another one.
    brief_country: str = ""
    # Plain lines about facts code had to decide (a leftover form value, a missing name), shown
    # on the report. Written by code only.
    fact_notes: list[str] = []
    # Sentences and list items in the brief that state a requirement, counted by code.
    requirement_candidates: int = 0
    is_brief: bool
    goals: Annotated[list[str], capped(config.LIST_CAP_SHORT)] = []
    warnings: Annotated[list[Signal], capped(config.LIST_CAP_MEDIUM)] = []
    rate: Rate | None = None
    team: Team | None = None
    start: date | None = None
    peak: str | None = None
    peak_quote: str | None = None  # the exact words from the brief that state the peak
    # The duration the brief states, found by code (domain/duration.py): its exact words and the
    # working days they mean (a range: the lower end, then the plan length).
    duration_quote: str | None = None
    duration_min_days: int | None = None
    duration_max_days: int | None = None
    flags: BoardFlags = BoardFlags()
    requirements: Annotated[list[Requirement], capped(config.MAX_REQUIREMENTS)] = []
    systems: Annotated[list[NamedSystem], capped(config.LIST_CAP_MEDIUM)] = []
