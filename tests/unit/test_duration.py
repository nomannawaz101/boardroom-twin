"""The duration a brief states (domain/duration.py) and long plans. Pure code, no model."""

import json
from datetime import date
from pathlib import Path

import pytest

from domain.cost import estimate_cost, stage_days
from domain.duration import (
    StatedDuration,
    duration_statement,
    plan_differs,
    planned_working_days,
    stated_duration,
)
from domain.timeline import plan_schedule
from schemas.cost import PhaseEffort
from tests.fixtures import briefs

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
START = date(2027, 1, 11)


@pytest.mark.parametrize(
    ("text", "low", "high"),
    [
        ("Target duration: 8 to 10 months", 174, 217),
        ("Target duration: 8–10 months", 174, 217),  # en dash
        ("Target Duration 8 to 10 months", 174, 217),
        ("Timeline: 12 weeks", 60, 60),
        ("We need the work delivered within a quarter.", 65, 65),
        ("The project must be complete within two quarters.", 130, 130),
        ("The engagement runs 6 months.", 130, 130),
        ("Go-live must happen within 45 working days.", 45, 45),
        ("The rollout must finish in 3-4 weeks.", 15, 20),
        ("Delivery by 1 March 2027 is required.", 36, 36),  # both ends counted
        ("We want delivery within 6 months.", 130, 130),
        ("The project will take about 12 weeks.", 60, 60),
        ("We expect about 12 weeks.", 60, 60),
        ("The work is expected to take 4 months.", 87, 87),
        ("We plan to build it over 6 months.", 130, 130),
    ],
)
def test_stated_durations(text: str, low: int, high: int) -> None:
    found = stated_duration(text, START)
    assert found is not None and (found.min_days, found.max_days) == (low, high)
    assert found.quote in text  # the brief's own words


@pytest.mark.parametrize(
    "text",
    [
        "Support tickets doubled in the past 6 months.",
        "We ship about 18000 parcels every month.",
        "Logs are kept for 12 months.",
        "Delivery by 1 March 2027 is required.",  # a deadline with no start date known
        "We want a new portal for our customers.",
    ],
)
def test_no_stated_duration(text: str) -> None:
    assert stated_duration(text, None) is None


@pytest.mark.parametrize(
    "text",
    [
        # Service levels and response targets.
        "The regional council has asked us to reach a first answer within 3 working days.",
        "The average first answer takes 12 days.",
        "A target of 99.5 percent monthly availability is acceptable.",
        "Tickets must be resolved within 5 days.",
        "We reply to each complaint within 2 weeks.",
        # Policies and periods that are not the project.
        "The final payment is released after acceptance and a 30-day warranty period.",
        "Cases are kept for 24 months and then deleted.",
        "The return is accepted (within 30 days, item eligible, value under a limit).",
        "Refunds take up to 10 days.",
        "Invoices are due within 30 days.",
        "Either side may end the contract with 3 months notice.",
        # Days with "within" or "in" alone, and a span with no project word.
        "We need it within 10 days.",
        "It must be ready in 20 days.",
        "Volumes double in the first two weeks of September.",
        # A milestone is not the total duration.
        "We want a first release for the support team after about four months.",
        "We want a first release of the project after 4 months.",
        "A pilot runs for 6 weeks before the project rollout.",
        # A go-live date with no project word: a deadline, not the engagement's length.
        "We need it live by March 1, 2027.",
        "The platform must be live and stable before 1 October 2027.",
    ],
)
def test_service_levels_policies_and_milestones_are_not_the_duration(text: str) -> None:
    assert stated_duration(text, START) is None


LONG_BRIEFS = ("long-brief-fr-transit.txt", "long-brief-uk-retail.txt")


@pytest.mark.parametrize("name", LONG_BRIEFS)
def test_the_long_briefs_state_no_duration(name: str) -> None:
    """Each states a service target, a policy period or a go-live date, and a first release,
    but never how long the project takes."""
    brief = (FIXTURES / "briefs" / name).read_text(encoding="utf-8")
    for start in (None, START, date(2027, 3, 15)):
        assert stated_duration(brief, start) is None


def test_the_sample_briefs_state_no_duration() -> None:
    for brief in briefs.SAMPLE_BRIEFS:
        assert stated_duration(brief, date(2026, 12, 7)) is None


def test_both_meridian_briefs_and_the_live_runs_copy() -> None:
    texts = [
        (FIXTURES / "briefs" / "meridian-brief.txt").read_text(encoding="utf-8"),
        (FIXTURES / "briefs" / "meridian-brief-ascii.txt").read_text(encoding="utf-8"),
        json.loads((FIXTURES / "meridian-gemini-run.json").read_text(encoding="utf-8"))["brief"],
    ]
    for text in texts:
        found = stated_duration(text, None)
        assert found is not None and (found.min_days, found.max_days) == (174, 217)


STATED = StatedDuration("Target duration: 8 to 10 months", 174, 217)


@pytest.mark.parametrize(
    ("planned", "differs"),
    [
        (20, True),  # the live run: 4 weeks against 8 to 10 months
        (130, True),  # more than 25 percent under the minimum
        (131, False),  # within 25 percent of the minimum
        (174, False),
        (217, False),
        (271, False),  # within 25 percent over the plan length
        (272, True),  # more than 25 percent over
    ],
)
def test_the_25_percent_rule_both_ways(planned: int, differs: bool) -> None:
    assert plan_differs(planned, STATED) is differs


def test_no_stated_duration_changes_nothing() -> None:
    assert plan_differs(20, None) is False


def test_the_statement_quotes_the_brief() -> None:
    assert duration_statement(STATED, 20) == (
        'The brief states "Target duration: 8 to 10 months"; this plan covers 20 working days.'
    )


@pytest.mark.parametrize("weeks", [30.0, 40.0, 50.0])
def test_long_plans_keep_whole_days_dates_and_cost(weeks: float) -> None:
    efforts = [
        PhaseEffort(no=1, engineers=4, weeks=weeks / 2),
        PhaseEffort(no=2, engineers=6, weeks=weeks / 2),
    ]
    days = stage_days(efforts)
    assert sum(days) == round(weeks * 5) and all(isinstance(d, int) for d in days)
    schedule = plan_schedule(START, [(e.no, d) for e, d in zip(efforts, days, strict=True)])
    assert planned_working_days(schedule, None) == sum(days)
    assert schedule.go_live > START and schedule.go_live.year in (2027, 2028)
    estimate = estimate_cost(efforts, 540.0, "USD")
    assert estimate.total == sum(
        e.engineers * d * 540.0 for e, d in zip(efforts, days, strict=True)
    )
    assert planned_working_days(None, estimate) == sum(days)
    assert 150 <= sum(days) <= 250
