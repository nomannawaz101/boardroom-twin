"""Requirements from the brief: numbered by code, covered by statements, gaps kept honest."""

from domain.requirements import coverage_line, numbered, requirement_gaps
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
