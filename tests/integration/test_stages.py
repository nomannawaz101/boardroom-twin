"""Stages 1 and 2 through the real endpoints, with the scripted fake model in place of Gemini."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import app
from llm.client import Runtime
from llm.fake import FakeChatModel, FakeClock, FakeStep, fail, reply_json, reply_text, reply_tool
from services import runtime as wiring
from tests.fixtures import briefs

TODAY = date(2026, 11, 28)

# A rich answer: at least three quoted requirements, one for each cue the brief uses ("peak").
NORTHWIND_REQS = [
    {
        "text": "Online claim status page",
        "kind": "goal",
        "quote": "We want an online claim status page",
    },
    {"text": "Budget is tight", "kind": "constraint", "quote": "Budget is tight this year"},
    {
        "text": "Calls peak in early January",
        "kind": "risk",
        "quote": "Claim calls peak in early January",
    },
]
NORTHWIND_CASE = {
    "is_brief": True,
    "requirements": NORTHWIND_REQS,
    "goals": ["fewer status calls", "status online any time"],
    "warnings": [
        {"text": "tight budget", "quote": "Budget is tight this year"},
        {"text": "invented worry", "quote": "the board hates risk"},
    ],
    "rate": {"amount": 600, "currency": "USD", "unit": "engineer-day"},
    "team": {"engineers": 2, "weeks": 4},
    "start": "2026-12-07",
    "peak": "early January",
    "flags": {
        "personal_data": True,
        "existing_systems": True,
        "contract_type": "tm",
        "function": "Claims Operations",
        "seniority": "large",
    },
}
DESIGN = {
    "parts": [
        {"name": "Status page", "purpose": "Customer looks up a claim"},
        {"name": "Read-only copy", "purpose": "Claim data for the page"},
        {"name": "Secure link", "purpose": "Sent by email"},
    ],
    "integrations": [{"system": "claims system", "how": "nightly copy", "read_only": True}],
    "phases": [
        {"no": 1, "name": "Status page", "scope": ["lookup"]},
        {"no": 2, "name": "Secure link", "scope": ["link"]},
    ],
    "out_of_scope": ["claim filing"],
}
SIZING = {
    "phases": [{"no": 1, "engineers": 2, "weeks": 2}, {"no": 2, "engineers": 2, "weeks": 2}],
    "day_rate": 600,
    "start": "2026-12-07",
    "notes": "Matches the planned team.",
}
# Neutral recommendations that pad a draft to the Proposal Manager's minimum claim count.
PLAIN_CLAIMS = [
    {"section": section, "text": f"A plain {section} recommendation.", "origin": "proposal"}
    for section in ("proposed_solution", "scope", "scope", "risks", "next_steps")
]
CLAIMS = {
    "claims": [
        {
            "section": "executive_summary",
            "text": "A self-service claim status page.",
            "origin": "proposal",
            "covers": ["R1", "R2", "R3"],
        },
        {
            "section": "client_situation",
            "text": "Budget is tight.",
            "origin": "brief",
            "quote": "Budget is tight this year",
        },
        {
            "section": "client_situation",
            "text": "The board loves us.",
            "origin": "brief",
            "quote": "the board loves us",
        },
        {"section": "risks", "text": "Saves $90,000 a year.", "origin": "proposal"},
        {"section": "team_cost", "text": "Costs $1.", "origin": "calculated"},
        *PLAIN_CLAIMS,
    ]
}


class Scripted:
    """Installs a fake model script for the next request and records what it was asked."""

    def __init__(self) -> None:
        self.model = FakeChatModel([])

    def load(self, script: list[FakeStep]) -> FakeChatModel:
        self.model = FakeChatModel(script)
        return self.model


async def no_wait(seconds: float) -> None:
    return None


def fake_runtime(model: FakeChatModel) -> Runtime:
    """The fake model on a fake clock: waits and pacing take no real time."""
    clock = FakeClock()
    return Runtime(model=model, sleep=clock.sleep, clock=clock)


@pytest.fixture
def scripted() -> Iterator[Scripted]:
    holder = Scripted()
    app.dependency_overrides[wiring.make_runtime] = lambda: fake_runtime(holder.model)
    app.dependency_overrides[wiring.today] = lambda: TODAY
    app.dependency_overrides[wiring.current_mode] = lambda: "full"
    yield holder
    app.dependency_overrides.clear()


client = TestClient(app)


def form(brief: str = briefs.NORTHWIND, **changes: object) -> dict[str, Any]:
    return {
        "client": "Northwind Insurance",
        "country": "Germany",
        "brief": brief,
        "confirmed_fake": True,
    } | changes


def discover_northwind(scripted: Scripted) -> dict[str, Any]:
    scripted.load([reply_json(NORTHWIND_CASE)])
    response = client.post("/api/discover", json=form())
    assert response.status_code == 200
    return response.json()


def state_from(discovered: dict[str, Any]) -> dict[str, Any]:
    keys = ("run_id", "mode", "brief", "case_file", "flags", "board_plan", "steps")
    return {key: discovered[key] for key in keys}


# The Risk & Compliance Analyst's answer in the draft scripts: one risk on the peak, one note.
ANALYST = {
    "risks": [
        {
            "text": "Go-live sits near the calls peak, so we will freeze changes in that window.",
            "covers": [],
        }
    ],
    "compliance": [{"text": "Which local data protection rules apply to claim status data."}],
}


def draft_script(sizing: dict[str, Any] = SIZING) -> list[FakeStep]:
    tool_args = {"phases": [{"no": 1, "people": 2, "days": 10}], "rate": 600}
    return [
        reply_json(DESIGN),
        reply_tool("cost_calculator", tool_args),
        reply_json(sizing),
        reply_json(CLAIMS),
        # The Risk & Compliance Analyst runs beside the Proposal Writer (Phase 5); the fake model
        # answers the writer first.
        reply_json(ANALYST),
    ]


# --- Stage 1: discover ---


def test_discover_returns_case_file_board_and_code_written_step(scripted: Scripted) -> None:
    body = discover_northwind(scripted)
    assert [s["id"] for s in body["board_plan"]["seats"]] == [
        "cfo",
        "vp_director",
        "enterprise_architect",
        "procurement",
        "security",
    ]
    assert body["board_plan"]["seats"][1]["title"] == "VP, Claims Operations"
    assert body["case_file"]["client"] == "Northwind Insurance"
    assert [w["text"] for w in body["case_file"]["warnings"]] == ["tight budget"]
    assert [w["text"] for w in body["ignored_signals"]] == ["invented worry"]
    assert body["checks"] == {"real_data": "passed", "injection": "passed", "is_brief": True}
    step = body["steps"][0]
    assert step["agent"] == "business_analyst" and step["tier"] == "haiku"
    assert "Code dropped 1 signal" in step["summary"]
    assert step["handoff_in"].startswith("Received from You: the brief (")
    assert step["handoff_out"] == (
        "Hands to Solution Architect and Board composer: the case file. "
        "The 5 flags choose the board."
    )


def test_the_brief_reaches_the_model_only_inside_the_marked_block(scripted: Scripted) -> None:
    discover_northwind(scripted)
    user_message = scripted.model.requests[0].messages[1]["content"]
    assert "<client_brief>\n" + briefs.NORTHWIND + "\n</client_brief>" in user_message


def test_not_a_brief_stops_after_the_business_analyst(scripted: Scripted) -> None:
    model = scripted.load([reply_json({"is_brief": False})])
    response = client.post("/api/discover", json=form(briefs.NOT_A_BRIEF))
    assert response.json() == {
        "error": "not_a_brief",
        "message": "This does not look like a client brief.",
    }
    assert len(model.requests) == 1


def test_real_data_is_stopped_before_any_ai_call(scripted: Scripted) -> None:
    model = scripted.load([])
    response = client.post("/api/discover", json=form(briefs.HOSTILE_REAL_DATA))
    assert response.status_code == 422
    assert response.json()["error"] == "input_blocked"
    assert "07700" not in response.text and "gmail" not in response.text
    assert model.requests == []


def test_too_long_brief_is_refused_with_its_limit(scripted: Scripted) -> None:
    scripted.load([])
    response = client.post("/api/discover", json=form("a" * 15_001))
    assert response.status_code == 422
    assert response.json()["error"] == "too_long"


def test_injection_gives_a_notice_and_continues(scripted: Scripted) -> None:
    # The Northwind quotes are not in this brief: the answer is thin and asked once more.
    scripted.load([reply_json(NORTHWIND_CASE)] * 2 + [reply_json({})])
    response = client.post("/api/discover", json=form(briefs.HOSTILE_INJECTION))
    body = response.json()
    assert body["checks"]["injection"] == "notice"
    assert body["notices"]


def test_broken_key_gives_a_friendly_error_not_a_crash(scripted: Scripted) -> None:
    scripted.load([fail("auth")])
    body = client.post("/api/discover", json=form()).json()
    assert body["error"] == "budget_used_up"
    assert "key" not in body["message"].lower()


def test_model_that_keeps_failing_gives_step_failed(scripted: Scripted) -> None:
    scripted.load([fail("server")] * 3)
    assert client.post("/api/discover", json=form()).json()["error"] == "step_failed"


def test_bad_json_every_time_gives_step_failed(scripted: Scripted) -> None:
    scripted.load([reply_text("not json")] * 4)
    assert client.post("/api/discover", json=form()).json()["error"] == "step_failed"


def test_a_malformed_request_gets_the_error_shape(scripted: Scripted) -> None:
    response = client.post("/api/discover", json={"brief": 5})
    assert response.status_code == 422
    assert set(response.json()) == {"error", "message"}


# --- Stage 2: draft ---


def test_draft_runs_three_agents_and_code_checks_every_claim(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted))
    model = scripted.load(draft_script())
    response = client.post("/api/draft", json=state)
    assert response.status_code == 200
    body = response.json()

    assert body["estimate"]["total"] == 24000
    assert body["schedule"]["go_live"] == "2027-01-04"
    claims = {c["id"]: c for c in body["claims"]}
    texts = [c["text"] for c in body["claims"]]
    assert "Total: 40 engineer-days, $24,000." in texts
    assert claims["C2"]["origin"] == "brief"  # real quote kept
    assert claims["C3"]["origin"] == "assumption"  # invented quote re-tagged
    assert claims["C4"]["origin"] == "assumption"  # invented $90,000 re-tagged
    assert claims["C5"]["origin"] == "derived"  # a model cannot write "calculated"
    assert body["retagged"] == ["C3", "C4"]
    assert all(c["locked"] for c in body["claims"] if c["origin"] == "calculated")

    agents = [s["agent"] for s in body["steps"]]
    assert agents == ["solution_architect", "delivery_manager", "proposal_manager", "risk_analyst"]
    architect, delivery, proposal, analyst = body["steps"]
    assert architect["handoff_out"] == "Hands to Delivery Manager: the 3-part design."
    assert delivery["tool_calls"][0]["tool"] == "cost_calculator"
    assert delivery["tool_calls"][0]["result"]["total"] == 12000
    assert delivery["handoff_out"] == (
        "Hands to Proposal Writer and Risk & Compliance Analyst: the locked cost, $24,000."
    )
    assert proposal["handoff_in"].startswith("Received from Delivery Manager:")
    assert "Code re-tagged 2 statements TO CONFIRM." in proposal["summary"]
    assert analyst["handoff_in"] == (
        "Received from Delivery Manager: the case file, the design and the schedule."
    )
    assert analyst["summary"].startswith("Named 1 risk and 1 compliance note that code kept")
    assert len(model.requests) == 5


def test_draft_inputs_never_include_the_full_brief(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted))
    model = scripted.load(draft_script())
    client.post("/api/draft", json=state)
    for request in model.requests:
        assert "<client_brief>" not in request.messages[1]["content"]


def test_a_rate_the_brief_does_not_state_leaves_the_cost_to_confirm(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted))
    state["case_file"]["rate"] = None
    scripted.load(draft_script(SIZING | {"day_rate": 999}))
    body = client.post("/api/draft", json=state).json()
    assert body["estimate"] is None
    assert any("the day rate and team size" in c["text"] for c in body["claims"])


def test_draft_rechecks_the_brief_from_the_browser(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted))
    state["brief"] = briefs.HOSTILE_REAL_DATA
    model = scripted.load(draft_script())
    response = client.post("/api/draft", json=state)
    assert response.json()["error"] == "input_blocked"
    assert model.requests == []


def test_draft_without_a_case_file_asks_to_start_again(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted)) | {"case_file": None}
    scripted.load([])
    body = client.post("/api/draft", json=state).json()
    assert body["error"] == "step_failed" and "start again" in body["message"]


def test_a_failed_architect_fails_the_stage_with_a_retry(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted))
    scripted.load([fail("server")] * 3)
    assert client.post("/api/draft", json=state).json()["error"] == "step_failed"


def test_not_a_brief_with_null_lists_still_stops_cleanly(scripted: Scripted) -> None:
    # Seen live: a model answers a non-brief with "goals": null instead of an empty list.
    reply = {"is_brief": False, "goals": None, "warnings": None, "rate": None, "flags": {}}
    model = scripted.load([reply_json(reply)])
    body = client.post("/api/discover", json=form(briefs.NOT_A_BRIEF)).json()
    assert body["error"] == "not_a_brief"
    assert len(model.requests) == 1


# --- Board composer through the Business Analyst (Harbor Freight, plan Appendix B) ---

HARBOR_FORM = {"client": "Harbor Freight Logistics", "country": "United States"}


HARBOR_REQS = [
    {
        "text": "One more support engineer",
        "kind": "goal",
        "quote": "add one full-time support engineer for 6 months",
    },
    {
        "text": "P2 tickets back to 2 days",
        "kind": "goal",
        "quote": "P2 tickets now take 5 days on average",
    },
    {
        "text": "Peak season November to January",
        "kind": "risk",
        "quote": "Their peak shipping season runs from November to January",
    },
]


def harbor_case(**flags: object) -> dict[str, Any]:
    base = {"personal_data": False, "contract_type": "tm", "function": "Support Operations"}
    return {"is_brief": True, "flags": base | flags, "requirements": HARBOR_REQS}


def test_harbor_with_no_existing_systems_gets_exactly_three_seats(scripted: Scripted) -> None:
    scripted.load([reply_json(harbor_case(existing_systems=False))])
    body = client.post("/api/discover", json=form(briefs.HARBOR_FREIGHT, **HARBOR_FORM)).json()
    assert [s["id"] for s in body["board_plan"]["seats"]] == ["cfo", "vp_director", "procurement"]


def test_harbor_with_unclear_flags_adds_architect_and_security(scripted: Scripted) -> None:
    scripted.load([reply_json(harbor_case(existing_systems=None, personal_data=None))])
    body = client.post("/api/discover", json=form(briefs.HARBOR_FREIGHT, **HARBOR_FORM)).json()
    assert [s["id"] for s in body["board_plan"]["seats"]] == [
        "cfo",
        "vp_director",
        "enterprise_architect",
        "procurement",
        "security",
    ]


# --- Answer shapes enforced through the stage ---


def test_a_one_part_design_is_retried_then_defaulted_and_flagged(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted))
    one_part = DESIGN | {"parts": DESIGN["parts"][:1]}
    tool_args = {"phases": [{"no": 1, "people": 2, "days": 10}], "rate": 600}
    script: list[FakeStep] = [reply_json(one_part)] * 4
    script += [reply_tool("cost_calculator", tool_args), reply_json(SIZING), reply_json(CLAIMS)]
    script += [reply_json(ANALYST)]
    model = scripted.load(script)
    body = client.post("/api/draft", json=state).json()
    architect = body["steps"][0]
    assert architect["status"] == "skipped" and "skipped" in architect["flags"]
    assert architect["attempts"] == 4
    assert body["design"]["parts"] == []
    assert (
        "parts: Value error, needs at least 2 items, got 1"
        in (model.requests[1].messages[-1]["content"])
    )


# --- Timeline and empty sections through the whole stage ---

SECTIONS = {
    "executive_summary",
    "client_situation",
    "proposed_solution",
    "scope",
    "timeline",
    "team_cost",
    "risks",
    "assumptions",
    "next_steps",
}


def sections_of(body: dict[str, Any]) -> set[str]:
    return {c["section"] for c in body["claims"]}


def timeline_of(body: dict[str, Any]) -> list[dict[str, Any]]:
    return [c for c in body["claims"] if c["section"] == "timeline"]


def test_with_a_start_date_the_timeline_has_dates_and_no_section_is_empty(
    scripted: Scripted,
) -> None:
    state = state_from(discover_northwind(scripted))
    scripted.load(draft_script())
    body = client.post("/api/draft", json=state).json()
    timeline = timeline_of(body)
    assert [c["text"] for c in timeline][-1].startswith("Go-live: Mon Jan 4, 2027")
    assert not any(c["text"].startswith("Duration:") for c in timeline)
    assert all(c["origin"] == "calculated" and c["locked"] for c in timeline)
    assert sections_of(body) == SECTIONS


def test_without_a_start_date_the_timeline_shows_the_duration_to_confirm(
    scripted: Scripted,
) -> None:
    state = state_from(discover_northwind(scripted))
    state["case_file"]["start"] = None
    scripted.load(draft_script(SIZING | {"start": None}))
    body = client.post("/api/draft", json=state).json()
    assert body["schedule"] is None
    assert [(c["text"], c["origin"], c["locked"]) for c in timeline_of(body)] == [
        (
            "Duration: 4 weeks (20 working days) from the start date. Start date to confirm.",
            "calculated",
            True,
        )
    ]
    assert any(
        "the start date" in c["text"] and c["origin"] == "assumption" for c in body["claims"]
    )
    assert sections_of(body) == SECTIONS


def test_no_section_is_empty_even_when_the_proposal_manager_is_skipped(
    scripted: Scripted,
) -> None:
    state = state_from(discover_northwind(scripted))
    tool_args = {"phases": [{"no": 1, "people": 2, "days": 10}], "rate": 600}
    script: list[FakeStep] = [reply_json(DESIGN), reply_tool("cost_calculator", tool_args)]
    # Skipped twice: the first answer, then the one retry for uncovered requirements. The
    # analyst, between them, is skipped too (four more unusable answers).
    script += [reply_json(SIZING)] + [reply_text("not json")] * 12
    scripted.load(script)
    body = client.post("/api/draft", json=state).json()
    assert body["steps"][2]["status"] == "skipped"
    assert sections_of(body) == SECTIONS


# --- Requirements from the brief (Phase 4c, item 5) ---

REQUIREMENTS = [
    {"text": "Fewer status calls", "kind": "goal", "quote": "Customers phone the contact centre"},
    {"text": "Budget is tight", "kind": "constraint", "quote": "Budget is tight this year"},
    {"text": "Invented need", "kind": "risk", "quote": "the board wants a mobile app"},
    {
        "text": "Calls peak in early January",
        "kind": "risk",
        "quote": "Claim calls peak in early January",
    },
]


def test_discover_keeps_quoted_requirements_and_numbers_them(scripted: Scripted) -> None:
    scripted.load([reply_json(NORTHWIND_CASE | {"requirements": REQUIREMENTS})])
    body = client.post("/api/discover", json=form()).json()
    requirements = body["case_file"]["requirements"]
    assert [(r["id"], r["text"]) for r in requirements] == [
        ("R1", "Fewer status calls"),
        ("R2", "Budget is tight"),
        ("R3", "Calls peak in early January"),
    ]
    assert "listed 3 requirements from the brief" in body["steps"][0]["summary"]


def with_requirements(scripted: Scripted) -> dict[str, Any]:
    scripted.load([reply_json(NORTHWIND_CASE | {"requirements": NORTHWIND_REQS})])
    return state_from(client.post("/api/discover", json=form()).json())


def covered(claims: dict[str, Any], ids: list[str]) -> dict[str, Any]:
    first = {**claims["claims"][0], "covers": ids}
    return {"claims": [first, *claims["claims"][1:]]}


def test_an_uncovered_requirement_gets_one_retry_naming_it(scripted: Scripted) -> None:
    state = with_requirements(scripted)
    script = draft_script()
    script[3] = reply_json(covered(CLAIMS, ["R1"]))  # first draft leaves R2 uncovered
    model = scripted.load([*script, reply_json(covered(CLAIMS, ["R1", "R2"]))])
    body = client.post("/api/draft", json=state).json()
    retry_user = model.requests[-1].messages[1]["content"]
    assert '"cover_these_requirements": [{"id": "R2"' in retry_user
    covers = {rid for c in body["claims"] for rid in c.get("covers", [])}
    assert covers == {"R1", "R2"}
    assert body["steps"][2]["status"] == "retried"


def test_a_requirement_still_uncovered_after_the_retry_stays_a_gap(scripted: Scripted) -> None:
    state = with_requirements(scripted)
    script = draft_script()
    script[3] = reply_json(covered(CLAIMS, ["R1"]))
    scripted.load([*script, reply_json(covered(CLAIMS, ["R1"]))])
    body = client.post("/api/draft", json=state).json()
    covers = {rid for c in body["claims"] for rid in c.get("covers", [])}
    assert covers == {"R1"}  # R2 is a gap, kept honest


def test_the_peak_keeps_its_date_and_becomes_a_requirement(scripted: Scripted) -> None:
    answer = NORTHWIND_CASE | {
        "peak": "calls peak",
        "peak_quote": "Claim calls peak in early January",
    }
    scripted.load([reply_json(answer)])
    body = client.post("/api/discover", json=form()).json()
    assert body["case_file"]["peak"] == "Claim calls peak in early January"
    [peak] = [r for r in body["case_file"]["requirements"] if r["kind"] == "risk"]
    assert peak["quote"] == "Claim calls peak in early January"


def test_discover_keeps_named_systems_with_a_real_quote(scripted: Scripted) -> None:
    systems = [
        {"name": "claims system", "quote": "Customers phone the contact centre"},
        {"name": "Existing Systems", "quote": "our whole estate"},
    ]
    scripted.load([reply_json(NORTHWIND_CASE | {"systems": systems})])
    body = client.post("/api/discover", json=form()).json()
    assert [s["name"] for s in body["case_file"]["systems"]] == ["claims system"]


# --- A thin Business Analyst answer gets one retry (Phase 4c follow-up, A) ---

BRIGHTWATER = __import__("json").loads(
    (
        __import__("pathlib").Path(__file__).resolve().parents[1]
        / "fixtures"
        / "brightwater-run.json"
    ).read_text(encoding="utf-8")
)["brief"]
THIN = {"is_brief": True, "goals": ["Production support"], "flags": {}}
RICH = {
    "is_brief": True,
    "flags": {
        "personal_data": True,
        "existing_systems": True,
        "contract_type": "tm",
        "function": "Operations",
        "seniority": "large",
    },
    "requirements": [
        {
            "text": "Customer data stays in the EU",
            "kind": "constraint",
            "quote": "requires all customer data to stay in the EU",
        },
        {
            "text": "Production access for named people only",
            "kind": "constraint",
            "quote": "access to production limited to named people",
        },
        {
            "text": "Handover with documentation and a runbook",
            "kind": "goal",
            "quote": "handed over with documentation and a runbook",
        },
        {
            "text": "Billing peak in late February",
            "kind": "risk",
            "quote": (
                "Winter bills go out in the last week of February and customer calls peak right"
                " after"
            ),
        },
        {
            "text": "Phase 2 decision in March",
            "kind": "later_phase",
            "quote": "A decision on a second phase",
        },
        {
            "text": "Budget cannot be extended",
            "kind": "constraint",
            "quote": "the budget is approved for this quarter only and cannot be extended",
        },
    ],
    "systems": [{"name": "legacy billing system", "quote": "A legacy billing system"}],
}


def brightwater_form() -> dict[str, Any]:
    return form(BRIGHTWATER, client="Brightwater Utilities")


def test_a_thin_answer_is_retried_once_naming_what_was_thin(scripted: Scripted) -> None:
    model = scripted.load([reply_json(THIN), reply_json(RICH)])
    body = client.post("/api/discover", json=brightwater_form()).json()
    retry_user = model.requests[1].messages[1]["content"]
    assert '"your_last_answer_was_thin"' in retry_user
    assert (
        "The brief mentions stay in the eu; list it as a requirement with its exact quote"
        in retry_user
    )
    assert "Every flag is unclear" in retry_user
    case_file = body["case_file"]
    assert len(case_file["requirements"]) == 6
    assert case_file["flags"]["contract_type"] == "tm"
    assert [s["name"] for s in case_file["systems"]] == ["legacy billing system"]
    assert body["steps"][0]["status"] == "retried"
    assert len(model.requests) == 2


def test_a_rich_answer_is_not_retried(scripted: Scripted) -> None:
    model = scripted.load([reply_json(RICH)])
    client.post("/api/discover", json=brightwater_form())
    assert len(model.requests) == 1


def test_still_thin_after_the_retry_gets_one_focused_requirements_pass(scripted: Scripted) -> None:
    extra = {"requirements": RICH["requirements"], "systems": RICH["systems"]}
    model = scripted.load([reply_json(THIN), reply_json(THIN), reply_json(extra)])
    body = client.post("/api/discover", json=brightwater_form()).json()
    assert len(model.requests) == 3
    focused = model.requests[2].messages[0]["content"]
    assert "list only its requirements and the systems it names" in focused
    assert '"still_missing"' in model.requests[2].messages[1]["content"]
    assert len(body["case_file"]["requirements"]) == 6
    first, pass_step = body["steps"]
    assert first["agent"] == pass_step["agent"] == "business_analyst"
    assert pass_step["label"] == "Business Analyst (extra requirements pass)"
    assert "extra_requirements_pass" in pass_step["flags"]
    assert pass_step["summary"].startswith("Extra requirements pass: listed 6 requirements")


def test_the_extra_pass_quotes_are_checked_too(scripted: Scripted) -> None:
    invented = {
        "requirements": [{"text": "x", "kind": "goal", "quote": "words the brief never says"}]
    }
    scripted.load([reply_json(THIN), reply_json(THIN), reply_json(invented)])
    body = client.post("/api/discover", json=brightwater_form()).json()
    assert all(
        r["quote"] != "words the brief never says" for r in body["case_file"]["requirements"]
    )


def test_an_unclear_contract_type_comes_from_the_brief_billing_phrase(scripted: Scripted) -> None:
    unclear = RICH | {"flags": {**RICH["flags"], "contract_type": None}}
    scripted.load([reply_json(unclear)])
    body = client.post("/api/discover", json=brightwater_form()).json()
    assert body["case_file"]["flags"]["contract_type"] == "tm"
    assert body["flags"]["contract_type"] == "tm"


def test_a_failed_stage_says_why_in_plain_words(scripted: Scripted) -> None:
    from llm.fake import fail

    scripted.load([fail("timeout")] * 8)
    body = client.post("/api/discover", json=form()).json()
    assert body["error"] == "step_failed" and body["cause"] == "service_busy"
    assert body["message"] == "The model service was busy. Please retry."


def test_the_daily_quota_fails_the_stage_at_once_with_no_retry(scripted: Scripted) -> None:
    scripted.load([fail("quota_exhausted")])
    body = client.post("/api/discover", json=form()).json()
    assert body == {
        "error": "step_failed",
        "message": "The model service has reached its daily limit. Please try again later.",
        "cause": "quota_exhausted",
        "retry": False,
    }
    assert len(scripted.model.requests) == 1


def test_a_busy_service_fails_the_stage_with_a_retry(scripted: Scripted) -> None:
    scripted.load([fail("rate_limit", 1.0)] * 3)
    body = client.post("/api/discover", json=form()).json()
    assert body["message"] == "The model service was busy. Please retry."
    assert (body["cause"], body["retry"]) == ("service_busy", True)


def test_a_stated_constraint_covered_only_by_an_assumption_gets_one_retry(
    scripted: Scripted,
) -> None:
    state = with_requirements(scripted)  # R2 "Budget is tight" is a constraint
    assumed = {
        "section": "assumptions",
        "text": "Confirm with the client: the budget is tight.",
        "origin": "assumption",
        "covers": ["R2"],
    }
    first = covered(CLAIMS, ["R1", "R3"])
    script = draft_script()
    script[3] = reply_json({"claims": [*first["claims"], assumed]})
    committed = {**assumed, "section": "scope", "text": "We will keep the work within budget."}
    committed["origin"] = "proposal"
    model = scripted.load([*script, reply_json({"claims": [*first["claims"], committed]})])
    body = client.post("/api/draft", json=state).json()
    retry_user = model.requests[-1].messages[1]["content"]
    assert '"commit_to_these_constraints": [{"id": "R2"' in retry_user
    assert '"cover_these_requirements"' not in retry_user
    texts = [c["text"] for c in body["claims"]]
    assert "We will keep the work within budget." in texts
    assert "Confirm with the client: the budget is tight." not in texts


# --- Public holidays in the draft (Phase 5, item 1) ---


def test_the_draft_skips_national_holidays_and_shows_the_tool_on_the_delivery_step(
    scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx2

    from tools import public_holidays

    entry = {"date": "", "name": "x", "countryCode": "DE", "global": True, "types": ["Public"]}

    def api(request: httpx2.Request) -> httpx2.Response:
        year = request.url.path.split("/")[-2]
        days = ["2026-12-25"] if year == "2026" else ["2027-01-01"]
        return httpx2.Response(200, json=[entry | {"date": d} for d in days])

    monkeypatch.setenv("PUBLIC_TOOLS", "on")
    public_holidays.use_transport(httpx2.MockTransport(api))
    try:
        state = state_from(discover_northwind(scripted))
        scripted.load(draft_script())
        body = client.post("/api/draft", json=state).json()
    finally:
        public_holidays.use_transport(None)
    schedule = body["schedule"]
    assert schedule["holidays_checked"] is True and schedule["holidays_source"] == "api"
    assert schedule["holidays"] == ["2026-12-25", "2027-01-01"]
    assert schedule["go_live"] == "2027-01-06"  # 2027-01-04 before, two weekday holidays later
    assert body["estimate"]["engineer_days"] == 40  # costed days unchanged
    texts = [c["text"] for c in body["claims"]]
    assert (
        "Dates skip weekends and national public holidays in Germany: "
        "Fri Dec 25, 2026 and Fri Jan 1, 2027." in texts
    )
    assert not any("public holidays are not checked yet" in t for t in texts)
    dm = next(s for s in body["steps"] if s["agent"] == "delivery_manager")
    holiday_call = next(c for c in dm["tool_calls"] if c["tool"] == "public_holidays")
    assert holiday_call["ok"] and holiday_call["input"]["country"] == "DE"
    assert holiday_call["result"]["source"] == "api"


# --- The Risk & Compliance Analyst never stops the draft (Phase 5, item 2) ---


@pytest.mark.parametrize(
    ("failures", "reason"),
    [
        ([fail("server")] * 3, "The model service was busy. Please retry."),
        ([fail("quota_exhausted")], "The model service has reached its daily limit."),
    ],
)
def test_a_failed_analyst_leaves_the_draft_complete_with_a_plain_reason(
    scripted: Scripted, failures: list[FakeStep], reason: str
) -> None:
    state = state_from(discover_northwind(scripted))
    script = draft_script()[:-1] + failures  # the analyst's answer is replaced by failures
    scripted.load(script)
    body = client.post("/api/draft", json=state).json()
    assert "error" not in body and body["claims"]
    analyst = next(s for s in body["steps"] if s["agent"] == "risk_analyst")
    assert analyst["status"] == "failed"
    assert analyst["summary"].startswith(f"Did not finish: {reason}")
    assert analyst["summary"].endswith("The proposal goes ahead without its risks.")
    assert not any(c["origin"] == "analyst" for c in body["claims"])


def test_the_analysts_checked_statements_join_the_draft(scripted: Scripted) -> None:
    state = state_from(discover_northwind(scripted))
    scripted.load(draft_script())
    body = client.post("/api/draft", json=state).json()
    risks = [c for c in body["claims"] if c["origin"] == "analyst"]
    assert [(c["section"], c["text"]) for c in risks] == [
        ("risks", "Go-live sits near the calls peak, so we will freeze changes in that window.")
    ]
    notes = [c for c in body["claims"] if "local data protection rules" in c["text"]]
    assert [(c["section"], c["origin"]) for c in notes] == [("assumptions", "assumption")]
    assert notes[0]["text"].startswith("Confirm with the client: ")


def test_the_draft_adds_the_reference_line_and_shows_the_rate_on_the_delivery_step(
    scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx2

    from tools import public_http

    rate = {"amount": 1.0, "base": "USD", "date": "2026-11-27", "rates": {"EUR": 0.91266}}

    def api(request: httpx2.Request) -> httpx2.Response:
        if "frankfurter" in request.url.host:
            return httpx2.Response(200, json=rate)
        return httpx2.Response(200, json=[])  # no holidays

    monkeypatch.setenv("PUBLIC_TOOLS", "on")
    public_http.use_transport(httpx2.MockTransport(api))
    try:
        state = state_from(discover_northwind(scripted))
        scripted.load(draft_script())
        body = client.post("/api/draft", json=state).json()
    finally:
        public_http.use_transport(None)
    assert body["estimate"]["reference"]["currency"] == "EUR"
    line = next(c for c in body["claims"] if c["text"].startswith("For reference:"))
    assert (line["section"], line["origin"], line["locked"]) == ("team_cost", "calculated", True)
    assert line["text"] == (
        "For reference: $24,000 is about 21,904 EUR at the Fri Nov 27, 2026 rate of 0.9127 "
        "(European Central Bank reference rate)."
    )
    dm = next(s for s in body["steps"] if s["agent"] == "delivery_manager")
    tools = [c["tool"] for c in dm["tool_calls"]]
    assert tools == ["cost_calculator", "public_holidays", "currency_rate"]
