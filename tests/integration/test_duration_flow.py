"""The stated duration through discover and draft, on the long briefs and the Meridian brief
(Phase 9b). A brief whose only spans are a service target, a policy period, a retention period,
a go-live date or a first release states no duration: the case file holds none, the Delivery
Manager gets no duration limit, no duration statement is added, the Brief check says so, and no
plan-length decision follows. Fake model only."""

from pathlib import Path

import pytest

from domain.report import plan_length_decision
from schemas.state import RunState
from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, draft_script, reply_json

BRIEFS = Path(__file__).resolve().parents[1] / "fixtures" / "briefs"
# A long brief is read again in parts on the fast tier: an empty answer for each part.
PARTS_ANSWERS = [reply_json({"requirements": [], "systems": []})] * 12
NO_DURATION = ("long-brief-fr-transit.txt", "long-brief-uk-retail.txt")
MERIDIAN = "meridian-brief-ascii.txt"


def run_to_draft(scripted: Scripted, name: str) -> tuple[dict, dict, str]:
    brief = (BRIEFS / name).read_text(encoding="utf-8")
    case = {**NORTHWIND_CASE, "client": "", "country": ""}
    scripted.load([reply_json(case), reply_json(case), *PARTS_ANSWERS])
    body = {"client": "", "country": "", "brief": brief, "confirmed_fake": True}
    found = client.post("/api/discover", json=body).json()
    assert "error" not in found, found
    model = scripted.load(draft_script())
    drafted = client.post("/api/draft", json=found["state"]).json()
    assert "error" not in drafted, drafted
    sizing_request = model.requests[1].messages[-1]["content"]  # the Delivery Manager's input
    return found, drafted, sizing_request


@pytest.mark.parametrize("name", NO_DURATION)
def test_a_brief_with_no_project_duration_sets_no_limit(scripted: Scripted, name: str) -> None:
    found, drafted, sizing_request = run_to_draft(scripted, name)
    case = found["case_file"]
    assert (case["duration_quote"], case["duration_min_days"], case["duration_max_days"]) == (
        None,
        None,
        None,
    )
    assert "stated_duration" not in sizing_request
    assert "working_days" not in sizing_request
    assert not [c for c in drafted["claims"] if c["text"].startswith("The brief states")]
    checks = {c["name"]: c for c in drafted["brief_checks"]}
    assert checks["duration"]["passed"] is True
    assert checks["duration"]["text"] == "The brief states no duration."
    assert plan_length_decision(RunState.model_validate(drafted["state"])) is None


def test_the_meridian_brief_still_states_8_to_10_months(scripted: Scripted) -> None:
    found, drafted, sizing_request = run_to_draft(scripted, MERIDIAN)
    case = found["case_file"]
    assert case["duration_quote"] == "Target Duration 8 to 10 months"
    assert (case["duration_min_days"], case["duration_max_days"]) == (174, 217)
    assert '"stated_duration"' in sizing_request and '"working_days": 217' in sizing_request
    checks = {c["name"]: c for c in drafted["brief_checks"]}
    assert checks["duration"]["text"].endswith(
        "the brief states 8 to 10 months (174 to 217 working days)."
    )
    assert plan_length_decision(RunState.model_validate(drafted["state"])) is not None
