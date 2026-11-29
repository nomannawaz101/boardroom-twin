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


# --- Item 2: "none" is no contract type ---


@pytest.mark.parametrize(
    ("value", "stated"),
    [
        ("fixed", "fixed"),
        ("tm", "tm"),
        ("other", "other"),
        (" TM ", "tm"),
        ("none", None),
        ("unknown", None),
        ("n/a", None),
        ("null", None),
        ("", None),
        (None, None),
    ],
)
def test_one_place_reads_the_contract_type(value: object, stated: str | None) -> None:
    from schemas.case_file import stated_contract_type

    assert stated_contract_type(value) == stated


def test_run_2s_fixed_price_line_is_flagged_and_replaced() -> None:
    from domain.claims import UNSTATED_BASIS, no_unstated_basis
    from schemas.case_file import stated_contract_type

    state = run_state("meridian-gemini-run-2.json")
    assert state.case_file is not None and state.case_file.flags.contract_type == "none"
    assert "The commercial model is fixed price." in [c.text for c in state.claims]
    check = checks_of(state)["commercial_basis"]
    assert not check.passed
    assert check.text == "The draft names a commercial basis the brief does not state."
    fixed = no_unstated_basis(state.claims, stated_contract_type("none"))
    texts = [c.text for c in fixed]
    assert "The commercial model is fixed price." not in texts
    assert texts.count(f"Confirm with the client: {UNSTATED_BASIS}") == 1


def test_the_writer_is_told_to_write_no_basis_without_a_stated_type() -> None:
    prompt = (
        Path(__file__).resolve().parents[2] / "agents" / "prompts" / "proposal_manager.md"
    ).read_text(encoding="utf-8")
    assert 'With any other value ("other", "none" or null), write no statement' in prompt


# --- Item 3: a chosen country the brief contradicts ---


def test_run_2_keeps_pakistan_and_says_the_brief_names_the_united_states() -> None:
    from domain.report import build_report

    state = run_state("meridian-gemini-run-2.json")
    assert state.case_file is not None
    assert (state.case_file.country, state.case_file.country_source) == ("Pakistan", "form")
    line = "You chose Pakistan. The brief names the United States."
    check = checks_of(state)["country_choice"]
    assert (check.passed, check.text) == (False, line)
    assert line in build_report(state).check_before_sending


def test_detect_from_the_brief_adds_no_line() -> None:
    state = run_state("meridian-gemini-run-2.json")
    assert state.case_file is not None
    detected = state.case_file.model_copy(
        update={"country": "United States", "country_source": "brief"}
    )
    assert "country_choice" not in checks_of(state.model_copy(update={"case_file": detected}))


def test_a_chosen_country_outside_the_list_also_conflicts() -> None:
    from domain.brief_facts import country_conflict, detect_country

    brief = "A grocery chain with 40 stores in Brazil wants online ordering."
    assert detect_country(brief) == "Brazil"
    assert country_conflict("France", "Brazil") == "You chose France. The brief names Brazil."


# --- Item 4: instructions asked as "Can you <verb> ...?" ---


def test_run_2s_three_questions() -> None:
    from domain.report import build_report

    assert build_report(run_state("meridian-gemini-run-2.json")).confirm_with_client == [
        "Can you secure internal board approval for the budget once clear costs are provided?",
        "Can you confirm the applicable local data protection and compliance rules with the "
        "client board?",
        "Can you confirm which data rules apply and how the work meets them?",
    ]


@pytest.mark.parametrize(
    ("action", "question"),
    [
        ("Obtain sign-off from finance.", "Can you obtain sign-off from finance?"),
        ("Approve the budget for 2027.", "Can you approve the budget for 2027?"),
        ("Send the interface specification.", "Can you send the interface specification?"),
        ("The budget covers 2027.", "Can you confirm that the budget covers 2027?"),
    ],
)
def test_an_instruction_keeps_its_own_verb(action: str, question: str) -> None:
    from domain.report import as_question

    assert as_question(action) == question


# --- Item 5: instructions to the bidder and open questions are not requirements ---


def test_bidder_instructions_and_open_questions_are_not_counted() -> None:
    from domain.requirements import requirement_candidates

    brief = (
        "The platform must track every shipment.\n"
        "Explain how the platform will scale.\n"
        "Estimate the cloud costs. Provide a delivery plan.\n"
        "## 4. Scope\n"
        "- Order intake\n"
        "- Describe your testing approach\n"
        "## 10. Open Questions\n"
        "1. Which warehouse systems will remain?\n"
        "2. Which ERP platforms are involved?\n"
    )
    assert requirement_candidates(brief) == 2  # the "must" sentence and "Order intake"


def test_the_meridian_counts_drop_and_the_note_follows() -> None:
    from domain.requirements import coverage_note, requirement_candidates

    meridian = (FIXTURES / "briefs" / "meridian-brief.txt").read_text(encoding="utf-8")
    assert requirement_candidates(meridian) == 74  # was 97
    run2 = run_state("meridian-gemini-run-2.json")
    assert requirement_candidates(run2.brief) == 49  # was 66
    assert coverage_note(10, 49) == (
        "The brief may contain more requirements: about 49 requirement sentences were found."
    )
    assert coverage_note(30, 49) == ""  # 30 is more than 60 percent of 49


# --- Item 8: the dates decision needs a dated peak ---


@pytest.mark.parametrize(
    ("fixture", "item_id"),
    [("meridian-gemini-run.json", "O6"), ("meridian-gemini-run-2.json", "O2")],
)
def test_no_dated_peak_asks_the_client_instead_of_a_dates_decision(
    fixture: str, item_id: str
) -> None:
    import config
    from domain.report import build_report
    from domain.tracker import flag_decisions, has_dated_peak
    from schemas.case_file import stated_contract_type

    state = run_state(fixture)
    assert state.case_file is not None and not has_dated_peak(state.case_file)
    before = next(t for t in state.tracker if t.id == item_id)
    assert before.decision_kind == "schedule"  # what the live run showed
    tracker = flag_decisions(
        state.tracker,
        stated_contract_type(state.case_file.flags.contract_type),
        state.estimate,
        state.claims,
        has_dated_peak(state.case_file),
    )
    after = next(t for t in tracker if t.id == item_id)
    assert (after.kind, after.decision, after.options) == ("C", False, [])
    assert after.resolve_hint == config.BUSY_DATES_QUESTION
    report = build_report(state.model_copy(update={"tracker": tracker}))
    assert "Choose how to handle the dates" not in report.decisions
    assert "Can you confirm which dates are busiest for you?" in report.confirm_with_client


def test_a_dated_peak_keeps_the_dates_decision() -> None:
    from domain.tracker import has_dated_peak
    from schemas.case_file import CaseFile

    dated = CaseFile(
        is_brief=True, peak="early January", peak_quote="Claim calls peak in early January"
    )
    assert has_dated_peak(dated)
    undated = CaseFile(is_brief=True, peak="peak periods", peak_quote="during peak periods")
    assert not has_dated_peak(undated)
    assert not has_dated_peak(CaseFile(is_brief=True))
    numeric = CaseFile(is_brief=True, peak="year end", peak_quote="busiest from 15/12 to 31/12")
    assert has_dated_peak(numeric)
