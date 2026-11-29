"""The live Meridian run, replayed: an uploaded brief with the start page's leftover Northwind
and Germany values. Code must read the client and country from the brief. Fake model only."""

import json
from pathlib import Path

from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, reply_json

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RUN = json.loads((FIXTURES / "meridian-gemini-run.json").read_text(encoding="utf-8"))
WRONG = {**NORTHWIND_CASE, "client": "Northwind Insurance", "country": "Germany"}

# A long brief is read again in parts (4 for the Meridian briefs): one answer each.
PARTS_ANSWERS = [reply_json({"requirements": [], "systems": []})] * 4


def discover(scripted: Scripted, client_field: str, country_field: str) -> dict:
    scripted.load([reply_json(WRONG), reply_json(WRONG), *PARTS_ANSWERS])
    body = {
        "client": client_field,
        "country": country_field,
        "brief": RUN["brief"],
        "confirmed_fake": True,
    }
    return client.post("/api/discover", json=body).json()


def test_leftover_form_values_are_replaced_by_the_briefs(scripted: Scripted) -> None:
    body = discover(scripted, "Northwind Insurance", "Germany")
    case = body["case_file"]
    assert (case["client"], case["country"]) == ("Meridian Distribution Group", "United States")
    assert (case["client_source"], case["country_source"]) == ("brief", "brief")
    assert body["country_code"] == "US"
    assert {"client", "country"} <= set(case["flags"]["assumed"])
    assert len(case["fact_notes"]) == 2
    assert "Northwind" not in json.dumps(body["board_plan"])


def test_empty_fields_are_read_from_the_brief(scripted: Scripted) -> None:
    body = discover(scripted, "", "")
    case = body["case_file"]
    assert (case["client"], case["country"]) == ("Meridian Distribution Group", "United States")
    assert case["fact_notes"] == []


def test_other_country_is_read_from_the_brief(scripted: Scripted) -> None:
    assert discover(scripted, "", "other")["case_file"]["country"] == "United States"


def test_an_unknown_form_country_is_refused(scripted: Scripted) -> None:
    body = {"client": "", "country": "Atlantis", "brief": RUN["brief"], "confirmed_fake": True}
    assert client.post("/api/discover", json=body).json()["error"] == "input_blocked"


# --- Stated duration (item 2) ---


def test_a_plan_far_shorter_than_the_brief_is_flagged_not_settled(scripted: Scripted) -> None:
    from domain.report import PLAN_LENGTH_OPTIONS, PLAN_LENGTH_TITLE, plan_length_decision
    from schemas.state import RunState
    from tests.integration.test_stages import draft_script

    found = discover(scripted, "", "")
    case = found["case_file"]
    assert (case["duration_min_days"], case["duration_max_days"]) == (174, 217)
    assert case["duration_quote"] in RUN["brief"]
    scripted.load(draft_script())
    drafted = client.post("/api/draft", json=found["state"]).json()
    assert "error" not in drafted, drafted
    # The stated duration reached the Delivery Manager as a fact.
    sizing_request = scripted.model.requests[1].messages[-1]["content"]
    assert '"working_days": 217' in sizing_request
    line = [c for c in drafted["claims"] if c["text"].startswith("The brief states")]
    assert len(line) == 1 and line[0]["origin"] == "brief" and line[0]["section"] == "timeline"
    assert line[0]["text"].endswith("this plan covers 20 working days.")  # as in the live run
    decision = plan_length_decision(RunState.model_validate(drafted["state"]))
    assert decision is not None and decision.title == PLAN_LENGTH_TITLE
    assert decision.options == PLAN_LENGTH_OPTIONS


def test_no_stated_duration_adds_nothing(scripted: Scripted) -> None:
    from tests.integration.test_stages import draft_script, form

    scripted.load([reply_json(NORTHWIND_CASE)])
    found = client.post("/api/discover", json=form()).json()
    assert found["case_file"]["duration_quote"] is None
    scripted.load(draft_script())
    drafted = client.post("/api/draft", json=found["state"]).json()
    assert not [c for c in drafted["claims"] if c["text"].startswith("The brief states")]


def test_a_chosen_country_stays_and_the_briefs_is_kept_beside_it(scripted: Scripted) -> None:
    case = discover(scripted, "", "Pakistan")["case_file"]
    assert (case["country"], case["country_source"], case["brief_country"]) == (
        "Pakistan",
        "form",
        "United States",
    )
