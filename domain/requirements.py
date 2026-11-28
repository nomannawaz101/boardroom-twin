"""Requirements from the brief (case file) and which proposal statements cover them.

The Business Analyst lists the requirements with an exact quote; code drops any whose quote is
not in the brief and numbers the rest R1, R2, ... The Proposal Manager tags each statement with
the requirement ids it covers. Code checks the cover; a requirement nothing covers is a gap,
shown as one, never hidden.
"""

from collections.abc import Sequence
from typing import Protocol

from schemas.case_file import Requirement

REQUIREMENT_PREFIX = "R"


class Covering(Protocol):
    covers: list[str]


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
