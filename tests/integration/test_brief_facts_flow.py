"""The live Meridian run, replayed: an uploaded brief with the start page's leftover Northwind
and Germany values. Code must read the client and country from the brief. Fake model only."""

import json
from pathlib import Path

from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, reply_json

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RUN = json.loads((FIXTURES / "meridian-gemini-run.json").read_text(encoding="utf-8"))
WRONG = {**NORTHWIND_CASE, "client": "Northwind Insurance", "country": "Germany"}


def discover(scripted: Scripted, client_field: str, country_field: str) -> dict:
    scripted.load(
        [reply_json(WRONG), reply_json(WRONG), reply_json({"requirements": [], "systems": []})]
    )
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
