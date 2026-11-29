"""Commercial basis and day rate (item 3): nothing about either that the brief does not state.
Fake model only."""

import json
import re
from pathlib import Path

from domain.claims import BASIS_TERMS, no_unstated_basis
from schemas.claims import Claim
from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, draft_script, reply_json
from tools import cost_calculator
from tools.registry import ToolContext, run_tool

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RUN = json.loads((FIXTURES / "meridian-gemini-run.json").read_text(encoding="utf-8"))
# The live run's case file: no rate, no contract type (the brief states neither).
CASE = {
    **NORTHWIND_CASE,
    "rate": None,
    "flags": {**NORTHWIND_CASE["flags"], "contract_type": None},
}

# A long brief is read again in parts (4 for the Meridian briefs): one answer each.
PARTS_ANSWERS = [reply_json({"requirements": [], "systems": []})] * 4


def claim(n: int, text: str, locked: bool = False) -> Claim:
    return Claim(id=f"C{n}", section="team_cost", text=text, origin="proposal", locked=locked)


def test_without_a_contract_type_every_basis_becomes_one_line_to_confirm() -> None:
    claims = [
        claim(1, "We will build the portal."),
        claim(2, "The commercial model is fixed price."),
        claim(3, "Work is billed on time and materials with a not-to-exceed cap."),
        claim(4, "Total: 40 engineer-days, $24,000.", locked=True),
    ]
    out = no_unstated_basis(claims, None)
    assert [c.text for c in out] == [
        "We will build the portal.",
        "Confirm with the client: the commercial basis for the engagement",
        "Total: 40 engineer-days, $24,000.",
    ]
    assert out[1].origin == "assumption" and out[1].section == "assumptions"


def test_with_a_contract_type_nothing_changes() -> None:
    claims = [claim(1, "The commercial model is time and materials.")]
    assert no_unstated_basis(claims, "tm") == claims


def test_the_cost_tool_refuses_a_rate_the_brief_does_not_state() -> None:
    args = json.dumps({"phases": [{"no": 1, "people": 2, "days": 10}], "rate": 600})
    refused = run_tool(cost_calculator.NAME, args, ToolContext(brief_numbers=frozenset({540.0})))
    assert not refused.ok and refused.result["error"] == cost_calculator.RATE_NOT_STATED
    assert "total" not in refused.result
    stated = run_tool(cost_calculator.NAME, args, ToolContext(brief_numbers=frozenset({600.0})))
    assert stated.ok and stated.result["total"] == 12000.0
    assert run_tool(cost_calculator.NAME, args, ToolContext()).ok  # code's own call: no check


def test_the_live_runs_invented_rate_leaves_no_number_anywhere(scripted: Scripted) -> None:
    scripted.load([reply_json(CASE), reply_json(CASE), *PARTS_ANSWERS])
    body = {"client": "", "country": "", "brief": RUN["brief"], "confirmed_fake": True}
    found = client.post("/api/discover", json=body).json()
    assert found["case_file"]["rate"] is None
    scripted.load(draft_script())  # the Delivery Manager calls the cost tool with a 600 rate
    drafted = client.post("/api/draft", json=found["state"]).json()
    assert "error" not in drafted, drafted
    assert drafted["estimate"] is None
    manager = next(s for s in drafted["steps"] if s["agent"] == "delivery_manager")
    assert [c for c in manager["tool_calls"] if c["tool"] == cost_calculator.NAME] == []
    assert "No day rate is stated" in manager["summary"]
    shown = json.dumps([drafted["claims"], drafted["steps"]])
    for number in ("24,000", "24000", "12,000", "12000", "$600", "600.0"):
        assert number not in shown, number
    # No commercial basis the brief does not state: at most the one line asking the client.
    named = [c["text"] for c in drafted["claims"] if BASIS_TERMS.search(c["text"])]
    assert all(re.search("commercial basis for the engagement", t) for t in named)
