"""Requirements from the brief (case file) and which proposal statements cover them.

The Business Analyst lists the requirements with an exact quote; code drops any whose quote is
not in the brief and numbers the rest R1, R2, ... The Proposal Manager tags each statement with
the requirement ids it covers. Code checks the cover; a requirement nothing covers is a gap,
shown as one, never hidden.
"""

import re
from collections.abc import Sequence
from typing import Protocol

from schemas.case_file import Requirement

REQUIREMENT_PREFIX = "R"
# Words that pin a busy period to a time: a month, a week or day, a season or a number.
DATE_TERMS = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b"
    r"|\b(?:week|weekend|month|quarter|year[- ]end|day|monday|tuesday|wednesday|thursday"
    r"|friday|saturday|sunday)s?\b|\b(?:winter|spring|summer|autumn|fall|christmas|holiday"
    r"|holidays|easter)\b|\d",
    re.IGNORECASE,
)
PEAK_TEXT = "Plan the work around the busy period: {peak}"


class Covering(Protocol):
    covers: list[str]


def dated(text: str | None) -> bool:
    return bool(text) and DATE_TERMS.search(text or "") is not None


def checked_peak(
    peak: str | None, quote: str | None, quote_in_brief: bool
) -> tuple[str | None, str | None]:
    """The peak as a date-bearing phrase with its exact quote. A peak without any date word
    takes its quote when that is in the brief and names a time; otherwise there is no peak."""
    quote = quote if quote and quote_in_brief else None
    if dated(peak):
        return peak, quote
    if quote and dated(quote):
        return quote, quote
    return None, None


def with_peak(
    requirements: list[Requirement], peak: str | None, quote: str | None
) -> list[Requirement]:
    """The peak is also a requirement (a risk the proposal must address), unless a listed
    requirement already quotes the same words."""
    if not peak or not quote:
        return requirements
    if any(
        quote.lower() in r.quote.lower() or r.quote.lower() in quote.lower() for r in requirements
    ):
        return requirements
    return [*requirements, Requirement(text=PEAK_TEXT.format(peak=peak), kind="risk", quote=quote)]


def numbered(requirements: list[Requirement]) -> list[Requirement]:
    """The requirements that passed the quote check, numbered R1, R2, ... in order."""
    return [
        r.model_copy(update={"id": f"{REQUIREMENT_PREFIX}{i}"})
        for i, r in enumerate(requirements, 1)
    ]


def covered_ids(statements: Sequence[Covering]) -> set[str]:
    return {rid for s in statements for rid in s.covers}


def requirement_gaps(
    requirements: list[Requirement], statements: Sequence[Covering]
) -> list[Requirement]:
    """Requirements no statement covers, in order."""
    covered = covered_ids(statements)
    return [r for r in requirements if r.id not in covered]


def coverage_line(requirements: list[Requirement], statements: Sequence[Covering]) -> str:
    """The coverage, such as "7 of 8 covered"; empty when the brief listed none."""
    if not requirements:
        return ""
    covered = len(requirements) - len(requirement_gaps(requirements, statements))
    return f"{covered} of {len(requirements)} covered"
