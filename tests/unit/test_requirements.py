"""Requirements from the brief: numbered by code, covered by statements, gaps kept honest."""

import pytest

from domain.requirements import checked_peak, coverage_line, numbered, requirement_gaps, with_peak
from schemas.case_file import Requirement
from schemas.claims import Claim


def req(text: str, kind: str = "constraint") -> Requirement:
    return Requirement.model_validate({"text": text, "kind": kind, "quote": text})


def test_requirements_are_numbered_in_order() -> None:
    reqs = numbered([req("Data stays in the EU"), req("Runbook at handover")])
    assert [r.id for r in reqs] == ["R1", "R2"]


def test_an_unknown_kind_becomes_none_rather_than_failing() -> None:
    assert Requirement.model_validate({"text": "x", "kind": "wish", "quote": "x"}).kind is None


def test_gaps_and_coverage_from_the_statements() -> None:
    reqs = numbered([req("A"), req("B"), req("C")])
    claims = [
        Claim(id="C1", section="scope", text="a", covers=["R1"]),
        Claim(id="C2", section="risks", text="b", covers=["R3", "R9"]),
    ]
    assert [r.id for r in requirement_gaps(reqs, claims)] == ["R2"]
    assert coverage_line(reqs, claims) == "2 of 3 extracted requirements covered"
    assert coverage_line([], claims) == ""


FEBRUARY = "Winter bills go out in the last week of February and customer calls peak right after"


def test_a_peak_without_a_date_takes_its_dated_quote() -> None:
    # The second Brightwater run kept only "customer calls peak right after".
    assert checked_peak("customer calls peak right after", FEBRUARY, True) == (FEBRUARY, FEBRUARY)


def test_a_dated_peak_is_kept_and_an_unchecked_quote_is_dropped() -> None:
    assert checked_peak("last week of February", FEBRUARY, True) == (
        "last week of February",
        FEBRUARY,
    )
    assert checked_peak("last week of February", "made up words", False) == (
        "last week of February",
        None,
    )
    assert checked_peak("right after", None, False) == (None, None)


def test_the_peak_becomes_a_risk_requirement_once() -> None:
    reqs = with_peak([], "last week of February", FEBRUARY)
    assert [(r.kind, r.quote) for r in reqs] == [("risk", FEBRUARY)]
    assert reqs[0].text == "Plan the work around the busy period: last week of February"
    already = [req("Billing peak").model_copy(update={"quote": "the last week of February"})]
    assert with_peak(already, "last week of February", FEBRUARY) == already
    assert with_peak([], "last week of February", None) == []


# --- A thin Business Analyst answer: fewer than 3 requirements, unclear flags, missed cues ---

BRIGHTWATER = __import__("json").loads(
    (
        __import__("pathlib").Path(__file__).resolve().parents[1]
        / "fixtures"
        / "brightwater-run.json"
    ).read_text(encoding="utf-8")
)["brief"]


def test_a_thin_answer_names_what_is_missing() -> None:
    from domain.requirements import thin_problems
    from schemas.case_file import BoardFlags

    problems = thin_problems([], BoardFlags(), BRIGHTWATER)
    assert problems[0].startswith("Only 0 requirements had an exact quote")
    assert problems[1] == "Every flag is unclear; set each flag the brief states facts for."
    cues = [p for p in problems if p.startswith("The brief mentions")]
    for cue in (
        "stay in the eu",
        "named people",
        "runbook",
        "documentation",
        "second phase",
        "peak",
        "cannot be extended",
    ):
        assert f"The brief mentions {cue}; list it as a requirement with its exact quote" in cues


def test_a_cue_is_met_when_a_requirement_quotes_its_sentence() -> None:
    from domain.requirements import missing_cues

    eu = Requirement(
        text="EU data", kind="constraint", quote="requires all customer data to stay in the EU"
    )
    assert "stay in the eu" not in missing_cues(BRIGHTWATER, [eu])
    assert "runbook" in missing_cues(BRIGHTWATER, [eu])


def test_two_answers_merge_without_repeats_and_keep_known_flags() -> None:
    from domain.requirements import merged_case_file
    from schemas.case_file import BoardFlags, CaseFile, NamedSystem

    first = CaseFile(is_brief=True, requirements=[req("A")], flags=BoardFlags(contract_type="tm"))
    second = CaseFile(
        is_brief=True,
        requirements=[req("A"), req("B")],
        systems=[NamedSystem(name="web portal", quote="an Angular web portal")],
        flags=BoardFlags(contract_type="fixed", personal_data=True),
    )
    merged = merged_case_file(first, second)
    assert [r.quote for r in merged.requirements] == ["A", "B"]  # the retry's list first
    assert merged.flags.contract_type == "tm" and merged.flags.personal_data is True
    assert [s.name for s in merged.systems] == ["web portal"]


@pytest.mark.parametrize(
    ("brief", "expected"),
    [
        (
            BRIGHTWATER,
            "tm",
        ),  # "billed time-and-materials at $540"; asks about a fixed price, unbilled
        ("Planned: 2 engineers, billed time-and-materials at $600 per engineer-day.", "tm"),
        ("Work is billing on a T&M basis.", "tm"),
        ("We are in month 3 of a fixed-price portal modernisation (contract $180,000).", "fixed"),
        ("A fixed fee, priced per phase.", "fixed"),
        (
            "Time and materials suits us. The quarterly report says how the work is billed.",
            None,
        ),
        ("Billed time and materials, or a fixed price contract.", None),  # both: stays unclear
        ("No contract words here.", None),
    ],
)
def test_contract_type_from_a_billing_phrase(brief: str, expected: str | None) -> None:
    from domain.requirements import contract_type_from_brief

    assert contract_type_from_brief(brief) == expected


def test_merged_requirements_and_the_peak_stay_within_the_cap() -> None:
    # A live Brightwater run merged 13 requirements past the cap of 10.
    from config import MAX_REQUIREMENTS
    from domain.requirements import merged_case_file
    from schemas.case_file import CaseFile

    first = CaseFile(is_brief=True, requirements=[req(f"first {n}") for n in range(10)])
    second = CaseFile(is_brief=True, requirements=[req(f"second {n}") for n in range(20)])
    merged = merged_case_file(first, second)
    assert len(merged.requirements) == MAX_REQUIREMENTS
    assert merged.requirements[0].quote == "second 0"
    with_the_peak = with_peak(merged.requirements, "last week of February", FEBRUARY)
    assert len(with_the_peak) == MAX_REQUIREMENTS and with_the_peak[-1].kind == "risk"
