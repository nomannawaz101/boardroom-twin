"""Phase 9 fixes found in the second live Meridian run. Pure code, no model."""

import json
from pathlib import Path

import pytest

from domain.brief_check import brief_check
from domain.duration import StatedDuration, comparison_text, plan_differs, planned_working_days
from schemas.claims import Claim
from schemas.state import RunState

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def run_state(name: str) -> RunState:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def checks_of(state: RunState) -> dict:
    assert state.case_file is not None
    result = brief_check(state.claims, state.case_file, state.brief, state.schedule, state.estimate)
    return {c.name: c for c in result.checks}


# --- Item 1: the plan length without an estimate or a schedule ---


def test_run_2_compares_the_plan_with_the_stated_duration() -> None:
    state = run_state("meridian-gemini-run-2.json")
    assert state.estimate is None and state.schedule is None  # no day rate, no start date
    assert planned_working_days(None, None, state.claims) == 215
    check = checks_of(state)["duration"]
    assert check.passed
    assert check.text == (
        "The plan covers 215 working days; the brief states 8 to 10 months "
        "(174 to 217 working days)."
    )


STATED = StatedDuration("Target Duration 8 to 10 months", 174, 217)


def duration_line(days: int) -> Claim:
    return Claim(
        id="C1",
        section="timeline",
        text=f"Duration: {days // 5} weeks ({days} working days) from the start date.",
        origin="calculated",
        locked=True,
    )


@pytest.mark.parametrize(
    ("days", "passed"),
    [
        (60, False),
        (130, False),
        (131, True),
        (174, True),
        (200, True),
        (217, True),
        (271, True),
        (272, False),
    ],
)
def test_below_inside_and_above_the_range(days: int, passed: bool) -> None:
    assert planned_working_days(None, None, [duration_line(days)]) == days
    assert plan_differs(days, STATED) is (not passed)
    assert comparison_text(STATED, days).startswith(f"The plan covers {days} working days;")


def test_an_unlocked_duration_line_is_not_the_plan() -> None:
    written = duration_line(200).model_copy(update={"locked": False, "origin": "proposal"})
    assert planned_working_days(None, None, [written]) == 0


def test_a_single_stated_length_reads_plainly() -> None:
    stated = StatedDuration("The engagement runs 6 months.", 130, 130)
    assert comparison_text(stated, 120) == (
        "The plan covers 120 working days; the brief states 6 months (130 working days)."
    )
