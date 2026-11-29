"""The client's name and country from the form and the brief (domain/brief_facts.py)."""

import json
from pathlib import Path

import pytest

import config
from domain.brief_facts import (
    THE_CLIENT,
    holiday_library_code,
    labelled_client,
    resolve_client,
    resolve_country,
)
from domain.risks import allowed_rules

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MERIDIAN_RUN = json.loads((FIXTURES / "meridian-gemini-run.json").read_text(encoding="utf-8"))
MERIDIAN = MERIDIAN_RUN["brief"]  # the live run's copy of the brief


# --- Client ---


def test_the_live_runs_leftover_sample_values_are_corrected_from_the_brief() -> None:
    client = resolve_client("Northwind Insurance", "Northwind Insurance", MERIDIAN)
    assert client.value == "Meridian Distribution Group" and client.source == "brief"
    assert client.note == (
        "The client name on the form (Northwind Insurance) is not in the brief, so it was not used."
    )
    country = resolve_country("Germany", "Germany", MERIDIAN)
    assert country.value == "United States" and country.source == "brief"
    assert country.code == "US"
    assert "Germany" in country.note


def test_a_name_the_user_typed_is_used() -> None:
    fact = resolve_client("Acme Rail", "Meridian Distribution Group", MERIDIAN)
    assert (fact.value, fact.source, fact.note) == ("Acme Rail", "form", "")


def test_a_sample_name_is_kept_when_the_brief_is_about_that_client() -> None:
    brief = "Northwind Insurance wants a claim status page for its customers."
    assert resolve_client("Northwind Insurance", "", brief).source == "form"


def test_the_models_name_is_used_only_when_the_brief_contains_it() -> None:
    brief = "Client: Meridian Distribution Group\nMeridian runs 12 distribution centers."
    assert resolve_client("", "Meridian Distribution Group", brief).value == (
        "Meridian Distribution Group"
    )
    # A name the brief does not contain: the labelled line decides instead.
    assert resolve_client("", "Northwind Insurance", brief).value == "Meridian Distribution Group"


@pytest.mark.parametrize(
    ("brief", "name"),
    [
        (
            "Client Meridian Distribution Group Fictional\nIndustry Logistics",
            "Meridian Distribution Group",
        ),
        ("Client: Meridian Distribution Group\n", "Meridian Distribution Group"),
        ("## Customer: Acme Rail Ltd\nWe need a portal.", "Acme Rail Ltd"),
        ("Organisation – City of Lund (fictional)\n", "City of Lund"),
        ("Company name: Blue Harbor Foods\n", "Blue Harbor Foods"),
        ("Customer support tickets doubled since autumn.\n", ""),  # a sentence, not a label
        ("We are a client-first company.\n", ""),
    ],
)
def test_a_labelled_client_line_near_the_start(brief: str, name: str) -> None:
    assert labelled_client(brief) == name


def test_no_name_anywhere_gives_the_client_with_a_plain_line() -> None:
    fact = resolve_client("", "Some Corp", "We need a new portal for our customers by spring.")
    assert fact.value == THE_CLIENT and fact.source == "assumed"
    assert fact.note == 'The brief does not name the client, so the proposal says "the client".'


# --- Country ---


@pytest.mark.parametrize(
    ("text", "country"),
    [
        ("Our 12 sites across the USA need one platform.", "United States"),
        ("We operate in the US and Canada.", "United States"),
        ("A retailer in the United States of America.", "United States"),
        ("Head office in the UK.", "United Kingdom"),
        ("Offices across the U.K. and Ireland.", "United Kingdom"),
        ("Our team in the UAE runs it.", "United Arab Emirates"),
        ("Ein Kunde aus Deutschland.", "Germany"),
    ],
)
def test_country_aliases(text: str, country: str) -> None:
    fact = resolve_country("", "", text)
    assert fact.value == country and fact.code == config.COUNTRIES[country]


def test_us_as_a_pronoun_is_not_a_country() -> None:
    assert resolve_country("", "", "Please help us move our billing.").value == ""


def test_a_country_outside_the_list_is_kept_as_written_with_no_rules() -> None:
    brief = "A grocery chain with 40 stores in Brazil wants online ordering."
    fact = resolve_country("other", "Brazil", brief)
    assert (fact.value, fact.code, fact.source) == ("Brazil", "", "brief")
    assert allowed_rules(fact.code) == ()  # regulation names only from the code-held list
    assert holiday_library_code("Brazil") == "BR"  # holidays from the library only


def test_no_country_named_is_unknown_never_a_default() -> None:
    fact = resolve_country("", "Germany", "We need a new portal by spring.")
    assert (fact.value, fact.code, fact.source) == ("", "", "assumed")
    assert "does not name the client's country" in fact.note


def test_a_country_the_user_chose_is_used() -> None:
    fact = resolve_country("France", "", "We need a new portal by spring.")
    assert (fact.value, fact.source) == ("France", "form")


def test_gdpr_only_for_the_eu_list() -> None:
    assert allowed_rules("DE") == ("GDPR",)
    assert allowed_rules("US") == ()
    assert allowed_rules("") == ()


def test_nothing_defaults_to_a_sample_value() -> None:
    root = Path(__file__).resolve().parents[2]
    page = (root / "static" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "selected>Germany" not in page
    assert "pickSample(samples[0]" not in app_js  # no sample is picked on load
