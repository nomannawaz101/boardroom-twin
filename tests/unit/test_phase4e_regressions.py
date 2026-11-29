"""Regressions from the phase-4d preview runs (Phase 4e): brightwater-run-4.json and
northwind-run-2.json. Each test feeds what the fixture recorded through today's code."""

import asyncio
import json
from pathlib import Path

from llm.client import Runtime, run_agent
from llm.fake import FakeChatModel, FakeClock, reply_json
from schemas.answers import ScoringSeatAnswer
from schemas.state import RunState

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def state(name: str) -> RunState:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def report_of(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))["report"]


# --- 5. Re-vote answers failed their first check: "previous" entries without "state" ---


def test_the_fixtures_show_every_revote_needing_a_retry_and_round_one_none() -> None:
    for name in ("northwind-run-2.json", "brightwater-run-4.json"):
        seats = [s for s in state(name).steps if s.stage in (3, 4) and s.agent != "bid_manager"]
        first = [s for s in seats if s.start_ms == min(x.start_ms for x in seats)]
        assert all(s.validation_retries == 0 for s in first)


def test_a_failed_check_is_recorded_on_the_step_without_the_reply_text() -> None:
    clock = FakeClock()
    missing_state = {"ratings": [], "quote": "Secret words.", "previous": [{"id": "O1"}]}
    model = FakeChatModel([reply_json(missing_state), reply_json({"previous": []})])
    runtime = Runtime(model=model, sleep=clock.sleep, clock=clock)
    step = asyncio.run(run_agent("cfo", "s", "u", ScoringSeatAnswer, runtime=runtime)).step
    assert step.validation_retries == 1
    assert step.validation_errors == ["previous.0.state: Field required"]
    assert "Secret words" not in json.dumps(step.model_dump())


def test_the_revote_rule_shows_the_entry_shape() -> None:
    from agents.board_seat import REVOTE_RULE
    from agents.common import read_prompt

    assert '{"id": "O1", "state": "partly"}' in REVOTE_RULE and 'not "status"' in REVOTE_RULE
    for prompt in ("scoring_seat", "gate_seat"):
        assert '"previous": [{"id": "O1", "state": "open"}]' in read_prompt(prompt)


def drafts_by_round(run: RunState) -> dict[int, list]:
    """The fixture's objections as the board raised them, round by round."""
    from domain.tracker import ItemDraft

    rounds: dict[int, list] = {}
    for t in run.tracker:
        rounds.setdefault(t.raised_round, []).append(
            ItemDraft(
                seat=t.seat,
                kind=t.kind,
                severity=t.severity,
                text=t.text,
                item_id=t.item_id,
                claim_ids=tuple(t.claim_ids),
                resolve_hint=t.resolve_hint,
            )
        )
    return rounds


def replayed(name: str) -> list:
    """The fixture's objections through today's tracker and decision code."""
    from domain.tracker import add_items, flag_decisions

    run = state(name)
    tracker: list = []
    for round_no, drafts in sorted(drafts_by_round(run).items()):
        tracker = add_items(tracker, drafts, round_no)
    return flag_decisions(tracker, "tm", run.estimate, run.claims)


# --- 1. Our own terms are always fixable by the proposal (kind O) ---


def test_northwind_own_terms_gate_items_are_kind_o_whatever_the_seat_said() -> None:
    from domain.tracker import gate_drafts
    from schemas.answers import GateObjection
    from schemas.board import ChecklistResult

    # The live run made data protection, access control and the pricing model client items.
    ids = ["data_protection", "access_control", "pricing_model", "data_rules_fit"]
    items = [ChecklistResult(id=i, label=i, must=True, status="not_met") for i in ids]
    said = [GateObjection(item_id=i, text="x", needs_client=True) for i in ids]
    kinds = {d.item_id: d.kind for d in gate_drafts("security", items, said)}
    assert kinds == {
        "data_protection": "O",
        "access_control": "O",
        "pricing_model": "O",
        "data_rules_fit": "C",  # the client's own data rules can still be the client's
    }


# --- 2. Every dates objection is one decision, whatever kind the seat gave ---


def test_brightwater_dates_objections_are_one_decision() -> None:
    tracker = replayed("brightwater-run-4.json")
    dates = [t for t in tracker if t.decision_kind == "schedule"]
    assert len(dates) == 1
    assert dates[0].options == [
        "Keep the dates",
        "Start later, after the peak",
        "Start earlier, so go-live is before the peak",
    ]


def test_northwind_a_client_kind_peak_objection_is_still_a_dates_decision() -> None:
    tracker = {t.seat: t for t in replayed("northwind-run-2.json") if t.decision}
    # The VP's December-to-January timeline objection was a C item in the live run.
    assert tracker["vp_director"].decision_kind == "schedule"


def test_the_report_shows_one_dates_decision_for_a_stored_run() -> None:
    from domain.report import decision_details
    from domain.tracker import flag_decisions

    run = state("brightwater-run-4.json")
    flagged = flag_decisions(run.tracker, "tm", run.estimate, run.claims)
    titles = [d.title for d in decision_details(flagged)]
    assert titles.count("Choose how to handle the dates") == 1


# --- 3. A budget-period objection is a question for the client, not a dates decision ---


def test_brightwater_quarter_budget_objection_asks_the_client_which_dates() -> None:
    budget = next(t for t in replayed("brightwater-run-4.json") if "budget" in t.text.lower())
    # The live run made the CFO's "budget approved for this quarter only" a dates decision.
    assert (budget.seat, budget.kind, budget.decision, budget.options) == ("cfo", "C", False, [])
    assert budget.resolve_hint == "Which dates does the approved budget period cover?"


# --- 4. The brief's commercial model is never re-tagged TO CONFIRM ---


def test_northwind_the_commercial_model_statement_stays_untagged() -> None:
    from domain.claims import honest_commercial_model
    from guards.output import quote_guard

    run = state("northwind-run-2.json")
    statement = next(
        c for c in run.claims if c.text == "The commercial model is time and materials."
    )
    # The live run: marked FROM BRIEF with a quote not word for word in the brief, so the quote
    # check made it TO CONFIRM, and Procurement then objected that no pricing model was stated.
    written = statement.model_copy(update={"origin": "brief", "quote": "billed on time"})
    honest = honest_commercial_model([written], "tm", run.brief)
    checked = quote_guard(honest, run.brief)
    assert checked.claims[0].origin == "derived" and checked.flagged_ids == []


# --- 6. An addition that restates an existing claim is refused (similarity >= 0.6) ---


def test_brightwater_restating_the_brief_fix_is_refused_as_a_duplicate() -> None:
    from domain.claims import apply_change, restates
    from schemas.answers import Change

    run = state("brightwater-run-4.json")
    before = [c for c in run.claims if c.id != "C19"]
    c19 = next(c for c in run.claims if c.id == "C19")
    # The live run added C19, which says what C3 (from the brief) already says.
    assert restates(before, c19.text)
    change = Change(objection_id="O3", action="add", text=c19.text, section="proposed_solution")
    assert apply_change(before, change).refused == "duplicate"
    extends = "The data feed may be late, so the page shows when it was last updated."
    assert not restates([c19.model_copy(update={"text": "The data feed may be late."})], extends)


# --- 7. A request for a design, plan, document or spec gets a named deliverable ---


def test_brightwater_a_design_request_gets_a_deliverable_not_a_restated_scope() -> None:
    from domain.revision import apply_bid_changes
    from schemas.answers import Change

    run = state("brightwater-run-4.json")
    claims = [c for c in run.claims if c.id != "C19"]
    o3 = next(t for t in run.tracker if t.id == "O3")  # "lacks a concrete technical design"
    tracker = [o3.model_copy(update={"status": "open", "answered_in": []})]
    restated = Change(
        objection_id="O3",
        action="add",
        text="We will fix the billing pipeline with duplicate detection and safe replay logic.",
    )
    deliverable = Change(
        objection_id="O3",
        action="add",
        text="Lumen Works will deliver a technical design document for message replay in Stage 1.",
    )
    rewrite = Change(objection_id="O3", action="replace", claim_id="C4", text=deliverable.text)
    new_claims, applied, _ = apply_bid_changes(
        claims, tracker, [restated, rewrite, deliverable], 1, run.brief
    )
    assert [c.outcome for c in applied] == ["no_deliverable", "no_deliverable", "applied"]
    added = new_claims[-1]
    assert (added.text, added.origin) == (deliverable.text, "commitment")


# --- 8. An assumption invents no rule, standard or figure ---


def test_brightwater_an_invented_data_retention_rule_is_refused() -> None:
    from domain.revision import apply_bid_changes, invented_terms
    from schemas.answers import Change

    run = state("brightwater-run-4.json")
    c2 = next(t for t in run.tracker if t.id == "C2")  # "Confirm which data rules apply..."
    tracker = [c2.model_copy(update={"status": "open", "answered_in": []})]
    # The live run's assumption: "EU data retention rules" appear in neither the objection nor
    # the brief.
    invented = next(c.text for c in run.claims if c.id == "C20")
    assert "retention" in invented_terms(invented, c2, run.brief)
    plain = "Confirm with the client: which data rules apply to customer data in the EU."
    _, applied, _ = apply_bid_changes(
        [c for c in run.claims if c.id != "C20"],
        tracker,
        [
            Change(objection_id="C2", action="assume", text=invented),
            Change(objection_id="C2", action="assume", text=plain),
        ],
        2,
        run.brief,
    )
    assert [c.outcome for c in applied] == ["invented", "applied"]


# --- 9. With several kinds of items open, the headline does not blame pricing alone ---


def test_brightwater_headline_names_the_open_decisions() -> None:
    from domain.report import build_report
    from domain.tracker import flag_decisions

    run = state("brightwater-run-4.json")
    tracker = flag_decisions(run.tracker, "tm", run.estimate, run.claims)
    report = build_report(run.model_copy(update={"tracker": tracker}))
    # The live run said "the open pricing decision is what holds it back", with a dates
    # decision, a client item and an open objection also in the way.
    assert report.headline == (
        "Draft 1 scored 5.9. After 2 revision rounds it scored 5.3. "
        "The score did not improve; the open decisions are what hold it back."
    )


# --- 10. Decision lines show the code-written title and options, never the hint ---


def test_brightwater_decision_lines_are_titles_not_reviewer_hints() -> None:
    from domain.report import build_report
    from domain.tracker import flag_decisions

    run = state("brightwater-run-4.json")
    tracker = flag_decisions(run.tracker, "tm", run.estimate, run.claims)
    report = build_report(run.model_copy(update={"tracker": tracker}))
    assert report.decisions == ["Choose the commercial model", "Choose how to handle the dates"]
    hints = {t.resolve_hint for t in run.tracker}
    assert not hints & set(report.decisions)
    assert [d.title for d in report.decision_details] == report.decisions


# --- 11. A client-situation note from the brief is not a Confirm item ---


def test_northwind_budget_is_tight_becomes_a_client_note_not_to_confirm() -> None:
    from guards.output import brief_facts_as_notes

    run = state("northwind-run-2.json")
    c9 = next(c for c in run.claims if c.id == "C9")
    # The live run: "Confirm with the client: Budget is tight this year." tagged TO CONFIRM.
    assert c9.origin == "assumption"
    [note] = brief_facts_as_notes([c9], run.brief)
    assert (note.section, note.origin, note.text) == (
        "client_situation",
        "brief",
        "Budget is tight this year.",
    )
    unknown = c9.model_copy(update={"text": "Confirm with the client: who joins the pilot."})
    assert brief_facts_as_notes([unknown], run.brief)[0].origin == "assumption"


def test_a_client_item_that_restates_the_brief_is_left_off_the_confirm_list() -> None:
    from domain.report import open_conditions

    run = state("northwind-run-2.json")
    note = run.tracker[0].model_copy(
        update={
            "id": "C9",
            "kind": "C",
            "decision": False,
            "status": "open",
            "resolve_hint": "Confirm that budget is tight this year.",
        }
    )
    assert "Confirm that budget is tight this year." not in open_conditions([note], run.brief)
    assert open_conditions([note], None) == ["Confirm that budget is tight this year."]


def test_brightwater_an_added_data_rules_answer_with_invented_regulations_is_refused() -> None:
    # The live 4e run: the editor "added" this to the data-rules line, which code files under
    # Assumptions, so the assume-only check let it through.
    from domain.revision import apply_bid_changes
    from schemas.answers import Change

    run = state("brightwater-run-4.json")
    c2 = next(t for t in run.tracker if t.id == "C2")  # data_rules_fit
    rules = c2.model_copy(update={"kind": "O", "status": "open", "answered_in": []})
    text = (
        "Applicable German data protection regulations have been identified and confirmed for "
        "all project activities."
    )
    added = Change(objection_id="C2", action="add", text=text)
    _, applied, _ = apply_bid_changes(run.claims, [rules], [added], 1, run.brief)
    assert [c.outcome for c in applied] == ["invented"]
