"""Requirements from the brief: numbered by code, covered by statements, gaps kept honest."""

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
    assert coverage_line(reqs, claims) == "2 of 3 covered"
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
