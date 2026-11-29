"""Regressions from the first full Northwind run on the gateway (Phase 10b):
tests/fixtures/northwind-claude-run.json. Model fields in the fixture are tier names only."""

import json
from datetime import date
from pathlib import Path

from domain.cost import estimate_cost, stage_days
from schemas.cost import PhaseEffort
from schemas.state import RunState

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind-claude-run.json"


def run() -> RunState:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def sized(state: RunState) -> list[PhaseEffort]:
    """The Delivery Manager's stages as it sized them (weeks), from the costed days."""
    return [
        PhaseEffort(no=p.no, engineers=p.engineers, weeks=p.days / 5)
        for p in state.estimate.phases  # type: ignore[union-attr]
    ]


# --- 6. Whole stage days that add up, and costed days equal scheduled days ---


def test_northwind_stage_days_are_whole_and_add_up_to_the_planned_days() -> None:
    state = run()
    # The live run costed 10, 7.5 and 2.5 days but scheduled 10, 8 and 3 (21): the CFO noticed.
    assert [p.days for p in state.estimate.phases] == [10.0, 7.5, 2.5]  # type: ignore[union-attr]
    assert [p.working_days for p in state.schedule.phases] == [10, 8, 3]  # type: ignore[union-attr]
    efforts = sized(state)
    assert stage_days(efforts) == [10, 8, 2]


def test_costed_days_equal_scheduled_days_and_go_live_follows() -> None:
    from services.draft import schedule_for

    efforts = sized(run())
    estimate = estimate_cost(efforts, 600, "USD")
    schedule = schedule_for(date(2026, 12, 7), efforts)
    assert schedule is not None
    assert [p.days for p in estimate.phases] == [p.working_days for p in schedule.phases]
    assert estimate.engineer_days == 40 and estimate.total == 24000
    assert schedule.go_live > schedule.phases[-1].end


def test_stage_days_round_half_up_and_keep_every_stage() -> None:
    def days(*weeks: float) -> list[int]:
        return stage_days([PhaseEffort(no=i, engineers=1, weeks=w) for i, w in enumerate(weeks, 1)])

    assert days(2, 1.3) == [10, 7]  # 16.5 days: 17, half rounds up
    assert days(0.1, 0.1) == [1, 1]  # a stage is never under one day
    assert days(4) == [20]


# --- 7. The cost calculator always runs for the Delivery Manager's stages ---


def test_northwind_the_cost_tool_step_is_recorded_when_the_model_skipped_it() -> None:
    from services.draft import with_cost_tool

    state = run()
    dm = next(s for s in state.steps if s.agent == "delivery_manager")
    # The live run: the main tier sized the stages without calling the tool.
    assert dm.tool_calls == []
    efforts = sized(state)
    step = with_cost_tool(dm, efforts, 600, "USD")
    [call] = step.tool_calls
    assert call.tool == "cost_calculator" and call.ok
    assert call.result["total"] == 24000 and [p["days"] for p in call.input["phases"]] == [10, 8, 2]
    assert with_cost_tool(step, efforts, 600, "USD").tool_calls == step.tool_calls  # never twice
    assert with_cost_tool(dm, efforts, None, "USD").tool_calls == []  # no rate, nothing to price


# --- 8. A client-only objection that is an instruction to us is ours (O) ---


def test_northwind_an_instruction_to_us_is_ours_and_a_contact_request_stays_the_clients() -> None:
    from domain.tracker import scoring_kind
    from schemas.answers import ScoringObjection

    state = run()
    items = {t.id: t for t in state.tracker}

    def kind(item_id: str) -> str:
        t = items[item_id]
        objection = ScoringObjection(text=t.text, resolve_hint=t.resolve_hint, needs_client=True)
        return scoring_kind(objection)

    # The live run marked both client-only. C3 asks us to state a maximum cache age; C4 asks
    # the client to name a technical contact.
    assert kind("C3") == "O"
    assert kind("C4") == "C"
    budget = ScoringObjection(
        text="x", resolve_hint="Provide your approved budget figure.", needs_client=True
    )
    assert scoring_kind(budget) == "C"


def test_client_list_items_are_questions_to_the_client() -> None:
    from domain.report import as_question

    assert as_question("Confirm which data rules apply and how the work meets them.") == (
        "Can you confirm which data rules apply and how the work meets them?"
    )
    assert as_question("Which dates does the approved budget period cover?") == (
        "Which dates does the approved budget period cover?"
    )
    assert as_question("Name a Northwind technical contact.") == (
        "Can you name a Northwind technical contact?"
    )
    assert as_question("The pilot group is the contact centre.") == (
        "Can you confirm that the pilot group is the contact centre?"
    )


# --- 9. A promise the Revision Editor writes is OUR COMMITMENT ---


def test_northwind_editor_promises_are_commitments_and_listed_to_check() -> None:
    from domain.report import build_report
    from domain.revision import apply_bid_changes
    from schemas.answers import Change

    state = run()
    o3 = next(t for t in state.tracker if t.id == "O3")
    tracker = [o3.model_copy(update={"status": "open", "answered_in": [], "decision": False})]
    promise = "We will show the claim status update time on every page."
    claims, applied, _ = apply_bid_changes(
        state.claims, tracker, [Change(objection_id="O3", action="add", text=promise)], 1
    )
    assert applied[0].outcome == "applied"
    added = next(c for c in claims if c.text == promise)
    assert added.origin == "commitment"
    report = build_report(state.model_copy(update={"claims": claims}))
    assert promise in report.check_before_sending


# --- Found in the final gateway run ---


def test_a_client_item_that_mentions_a_design_can_still_be_assumed() -> None:
    # The final run refused every assumption for C3 ("the claims system interface ... design")
    # as "no deliverable": the deliverable rule is for our own items only.
    from domain.revision import apply_bid_changes
    from schemas.answers import Change
    from schemas.state import TrackerItem

    state = run()
    item = TrackerItem(
        id="C3", seat="enterprise_architect", kind="C", raised_round=1,
        text="The claims system interface specification is still to confirm.",
        resolve_hint="Northwind confirms the interface design.",
    )  # fmt: skip
    ask = Change(
        objection_id="C3",
        action="assume",
        text="Confirm with the client: the claims system interface and its load limits.",
    )
    _, applied, _ = apply_bid_changes(state.claims, [item], [ask], 1, state.brief)
    assert [c.outcome for c in applied] == ["applied"]


def test_a_hint_naming_the_client_becomes_the_clients_question_only() -> None:
    from domain.report import as_question

    hint = (
        "Northwind confirms the interface, and Lumen Works restates the estimate against it "
        "or states that the price is conditional on it."
    )
    assert as_question(hint, "Northwind Insurance") == "Can you confirm the interface?"
    assert (
        as_question(
            "Northwind states the maximum cache age and the data rules, and Lumen Works lists the "
            "exact fields held in the cache.",
            "Northwind Insurance",
        )
        == "Can you state the maximum cache age and the data rules?"
    )
    assert as_question("Northwind Insurance owns the pilot list.") == (
        "Can you confirm that Northwind Insurance owns the pilot list?"
    )
