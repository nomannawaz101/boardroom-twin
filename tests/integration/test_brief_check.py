"""The Brief check (item 5): fixed rules after draft 1 and each revision. Fake model only."""

import json
from pathlib import Path

import pytest

from domain.brief_check import brief_check, without_leaked_names
from schemas.case_file import BoardFlags, CaseFile, Requirement
from schemas.claims import Claim
from schemas.cost import CostEstimate, PhaseCost
from tests.integration.conftest import Scripted
from tests.integration.test_stages import (
    CLAIMS,
    NORTHWIND_CASE,
    client,
    draft_script,
    reply_json,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RUN = json.loads((FIXTURES / "meridian-gemini-run.json").read_text(encoding="utf-8"))
PARTS_ANSWERS = [reply_json({"requirements": [], "systems": []})] * 4
MERIDIAN = CaseFile(
    is_brief=True,
    client="Meridian Distribution Group",
    country="United States",
    flags=BoardFlags(contract_type=None),
)


def statement(n: int, text: str, section: str = "scope") -> Claim:
    return Claim(id=f"C{n}", section=section, text=text, origin="proposal")


def by_name(checks: list) -> dict:
    return {c.name: c for c in checks}


def test_a_leaked_client_name_is_replaced_and_reported() -> None:
    claims = [
        statement(1, "Northwind Insurance wants an online claim status page."),
        statement(2, "Meridian Distribution Group runs 12 distribution centers."),
    ]
    fixed, removed = without_leaked_names(claims, MERIDIAN, RUN["brief"])
    assert fixed[0].text == "Meridian Distribution Group wants an online claim status page."
    assert removed == [
        "A statement named Northwind Insurance, which is not in the brief; it now says "
        "Meridian Distribution Group."
    ]


def test_a_name_the_brief_contains_is_not_a_leak() -> None:
    brief = "We compare ourselves with Northwind Insurance."
    claims = [statement(1, "Northwind Insurance is a peer.")]
    assert without_leaked_names(claims, MERIDIAN, brief) == (claims, [])


def test_every_check_passes_on_a_clean_draft() -> None:
    claims = [
        statement(1, "We will build a logistics platform for Meridian Distribution Group."),
        statement(2, "Confirm with the client: the commercial basis for the engagement"),
    ]
    case = MERIDIAN.model_copy(update={"requirement_candidates": 0})
    result = brief_check(claims, case, RUN["brief"], None, None)
    assert all(c.passed for c in result.checks), result.checks
    assert [c.name for c in result.checks] == [
        "client",
        "foreign_client",
        "country",
        "duration",
        "commercial_basis",
        "requirements",
    ]


def test_each_failed_check_says_why() -> None:
    claims = [
        statement(1, "The proposal serves Northwind Insurance in Germany under GDPR."),
        statement(2, "The commercial model is fixed price.", "team_cost"),
    ]
    case = MERIDIAN.model_copy(
        update={
            "duration_quote": "Target Duration 8 to 10 months",
            "duration_min_days": 174,
            "duration_max_days": 217,
            "requirements": [Requirement(id="R1", text="t", kind="goal", quote="q")],
            "requirement_candidates": 66,
        }
    )
    estimate = CostEstimate(
        phases=[PhaseCost(no=1, engineers=2, days=20.0, rate=600.0, cost=24000.0)],
        engineer_days=40.0,
        total=24000.0,
        currency="USD",
    )
    checks = by_name(brief_check(claims, case, RUN["brief"], None, estimate).checks)
    assert not checks["foreign_client"].passed
    assert checks["country"].text == (
        "The draft names Germany and names GDPR, but the client is in United States."
    )
    assert not checks["duration"].passed
    assert checks["duration"].text == (
        "The plan covers 20 working days; the brief states 8 to 10 months "
        "(174 to 217 working days)."
    )
    assert (
        checks["commercial_basis"].text
        == "The draft names a commercial basis the brief does not state."
    )
    assert checks["requirements"].text.startswith("The brief may contain more requirements")
    assert checks["client"].passed  # the leaked name now reads Meridian Distribution Group


def test_the_draft_carries_the_check_and_the_report_lists_it(scripted: Scripted) -> None:
    from tests.integration.test_board import NORTHWIND_ANSWERS

    case = {**NORTHWIND_CASE, "client": "Northwind Insurance", "country": "Germany"}
    scripted.load([reply_json(case), reply_json(case), *PARTS_ANSWERS])
    body = {"client": "", "country": "", "brief": RUN["brief"], "confirmed_fake": True}
    found = client.post("/api/discover", json=body).json()
    # The writer leaks the name of another sample's client into the summary.
    leaky = {**CLAIMS, "claims": [dict(c) for c in CLAIMS["claims"]]}
    leaky["claims"][0]["text"] = "A self-service status page for Northwind Insurance."
    script = draft_script()
    script[3] = reply_json(leaky)
    scripted.load(script)
    drafted = client.post("/api/draft", json=found["state"]).json()
    assert "error" not in drafted, drafted
    assert not [c for c in drafted["claims"] if "Northwind" in c["text"]]
    assert drafted["brief_changes"] and "Northwind Insurance" in drafted["brief_changes"][0]
    checks = {c["name"]: c for c in drafted["brief_checks"]}
    assert checks["foreign_client"]["passed"] is False
    assert checks["client"]["passed"] is True
    scripted.load([reply_json(a) for a in NORTHWIND_ANSWERS])
    voted = client.post("/api/board", json=drafted["state"]).json()
    assert "error" not in voted, voted
    report = client.post("/api/report", json=voted["state"]).json()["report"]
    assert [c["name"] for c in report["brief_checks"]][0] == "client"
    assert drafted["brief_changes"][0] in report["check_before_sending"]
    assert report["brief_notes"] == []  # the form fields were empty: nothing to explain


# --- Phase 9b: the client's name, matched ignoring accents, case and punctuation ---


VALDORE = MERIDIAN.model_copy(update={"client": "Valdoré Regional Transit Authority"})


@pytest.mark.parametrize(
    "text",
    [
        "We will build a complaints portal for Valdoré Regional Transit Authority.",
        "We will build a complaints portal for Valdore Regional Transit Authority.",
        "VALDORE REGIONAL TRANSIT AUTHORITY needs one portal.",
        "The Valdore-Regional Transit Authority, in short, needs one portal.",
    ],
)
def test_the_client_matches_without_accents_case_or_punctuation(text: str) -> None:
    check = by_name(brief_check([statement(1, text)], VALDORE, "", None, None).checks)["client"]
    assert check.passed, check.text


@pytest.mark.parametrize(
    "text",
    [
        "We will build a complaints portal for the transit authority.",
        "We will build a portal for Valdoreland Regional Transit Authority.",
    ],
)
def test_a_different_or_partial_name_does_not_match(text: str) -> None:
    check = by_name(brief_check([statement(1, text)], VALDORE, "", None, None).checks)["client"]
    assert not check.passed
    assert check.text == "No statement names the client (Valdoré Regional Transit Authority)."


def test_code_adds_no_client_name_to_the_statements() -> None:
    claims = [statement(1, "We will build a complaints portal.")]
    result = brief_check(claims, VALDORE, "", None, None)
    assert [c.text for c in result.claims] == ["We will build a complaints portal."]
