"""What code reads from a brief on the start page (/api/read-brief): no model, nothing kept."""

import json
from pathlib import Path

import pytest

from llm.gateway import GatewayModel
from tests.integration.test_stages import client

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BRIEFS = FIXTURES / "briefs"


@pytest.fixture(autouse=True)
def no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> GatewayModel:
        raise AssertionError("the model client was constructed")

    monkeypatch.setattr(GatewayModel, "from_env", staticmethod(refuse))


def read(brief: str) -> dict:
    response = client.post("/api/read-brief", json={"brief": brief})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("name", "client_name", "country"),
    [
        ("meridian-brief.txt", "Meridian Distribution Group", "United States"),
        ("meridian-brief-ascii.txt", "Meridian Distribution Group", "United States"),
        ("brief-fr-transit.txt", "Valdoré Regional Transit Authority", "France"),
        ("brief-uk-retail.txt", "", "United Kingdom"),  # no labelled client line
        ("brief-uae-clinic.txt", "", "United Arab Emirates"),
    ],
)
def test_the_briefs(name: str, client_name: str, country: str) -> None:
    found = read((BRIEFS / name).read_text(encoding="utf-8"))
    assert (found["client"], found["country"], found["listed"]) == (client_name, country, True)


def test_the_live_runs_brief_gives_the_united_states() -> None:
    run = json.loads((FIXTURES / "meridian-gemini-run-2.json").read_text(encoding="utf-8"))
    assert read(run["brief"])["country"] == "United States"


def test_no_client_and_no_country() -> None:
    assert read("We want a new portal for our customers before the busy season.") == {
        "client": "",
        "country": "",
        "listed": False,
    }


def test_a_country_outside_the_list() -> None:
    found = read("Client: Ipanema Foods\nA grocery chain with 40 stores in Brazil.")
    assert (found["client"], found["country"], found["listed"]) == (
        "Ipanema Foods",
        "Brazil",
        False,
    )


def test_two_countries_gives_the_first_named() -> None:
    found = read("Our head office is in Ireland and our warehouse is in Poland.")
    assert (found["country"], found["listed"]) == ("Ireland", True)
