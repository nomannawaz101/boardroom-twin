"""Regressions from the phase-4e preview runs (Phase 4f): brightwater-run-5.json and
northwind-run-3.json. Each test feeds what the fixture recorded through today's code."""

import json
from pathlib import Path

from domain.tracker import flag_decisions
from schemas.state import RunState, TrackerItem

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def state(name: str) -> RunState:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def flagged(name: str) -> dict[str, TrackerItem]:
    run = state(name)
    return {t.id: t for t in flag_decisions(run.tracker, "tm", run.estimate, run.claims)}


# --- 1. A budget period is the client's question, before the locked-claim rule ---


def test_brightwater_quarter_approved_funds_on_the_locked_total_is_a_client_question() -> None:
    item = flagged("brightwater-run-5.json")["C1"]
    # The live run: "must fit within our current quarter's approved funds" on the locked
    # total C15 became a locked-fact decision titled "Make this decision".
    assert item.claim_ids == ["C15"]
    assert (item.kind, item.decision, item.options) == ("C", False, [])
    assert item.resolve_hint == "Which dates does the approved budget period cover?"


def test_a_locked_refusal_on_a_budget_period_objection_asks_the_client() -> None:
    from domain.revision import apply_bid_changes
    from schemas.answers import Change

    run = state("brightwater-run-5.json")
    c1 = next(t for t in run.tracker if t.id == "C1")
    plain = c1.model_copy(update={"kind": "O", "decision": False, "options": []})
    change = Change(objection_id="C1", action="replace", claim_id="C15", text="Total: $70,000.")
    _, applied, tracker = apply_bid_changes(run.claims, [plain], [change], 1, run.brief)
    assert applied[0].outcome == "locked"
    assert (tracker[0].kind, tracker[0].decision) == ("C", False)
    assert tracker[0].resolve_hint == "Which dates does the approved budget period cover?"


# --- 2. A locked-fact decision names its subject ---


def test_a_locked_fact_decision_names_its_subject_never_make_this_decision() -> None:
    from domain.report import decision_details

    run = state("brightwater-run-5.json")
    cost = TrackerItem(
        id="O9", seat="cfo", kind="O", text="Three engineers are too many.",
        resolve_hint="Use two.", claim_ids=["C15"], raised_round=1,
    )  # fmt: skip
    dates = cost.model_copy(update={"id": "O10", "text": "Stage 1 is long.", "claim_ids": ["C16"]})
    tracker = flag_decisions([cost, dates], "tm", run.estimate, run.claims)
    titles = [d.title for d in decision_details(tracker)]
    assert titles == ["Decide about the total cost", "Choose how to handle the dates"]
    assert "Make this decision" not in json.dumps(
        [d.model_dump() for d in decision_details(tracker)]
    )


# --- 3. Code writes the "Confirm with the client:" prefix once, with no tag words ---


def test_northwind_tag_words_and_repeated_prefixes_leave_the_statement_text() -> None:
    from domain.claims import clean_statements, statement_text

    run = state("northwind-run-3.json")
    c10 = next(c for c in run.claims if c.id == "C10")
    # The live run: "Confirm with the client: TO CONFIRM additional support requirements..."
    assert "TO CONFIRM" in c10.text
    [cleaned] = clean_statements([c10])
    assert cleaned.text == (
        "Confirm with the client: additional support requirements during the peak period."
    )
    twice = "Confirm with the client: confirm with the client: TO CONFIRM: who joins the pilot."
    assert statement_text(twice, True) == "Confirm with the client: who joins the pilot."
    assert statement_text("TO CONFIRM - We will deliver a runbook.", False) == (
        "We will deliver a runbook."
    )


# --- 4. A drafted TO CONFIRM line that names something invented is dropped ---


def test_northwind_an_invented_drafted_assumption_is_not_grounded() -> None:
    from domain.claims import grounded_assumption

    run = state("northwind-run-3.json")
    source = f"{run.brief} {run.case_file.model_dump_json()}"  # type: ignore[union-attr]
    c10 = next(c for c in run.claims if c.id == "C10")
    assert not grounded_assumption(c10.text, source)
    for unknown in (
        "Confirm with the client: the client must provide timely access to existing systems.",
        "Confirm with the client: Budget is tight this year.",
    ):
        assert grounded_assumption(unknown, source)


# --- 5. A statement covering a stated constraint is OUR COMMITMENT ---


def test_brightwater_statements_on_stated_constraints_are_our_commitments() -> None:
    from domain.requirements import committed_constraints

    run = state("brightwater-run-5.json")
    claims = {
        c.id: c
        for c in committed_constraints(run.claims, run.case_file.requirements)  # type: ignore[union-attr]
    }
    # The live run left "We will keep all customer data in the EU." (R6) and the handover
    # documentation and runbook (R8) untagged, so they were missing from Check before sending.
    assert claims["C4"].origin == "commitment" and claims["C6"].origin == "commitment"
    assert claims["C8"].origin == "brief" and claims["C9"].origin == "brief"
    assert claims["C1"].origin == "proposal"  # covers goals only


# --- 6. A statement that only restates a brief fact is FROM BRIEF ---


def test_brightwater_the_second_phase_decision_is_from_the_brief() -> None:
    from guards.output import brief_facts_as_notes

    run = state("brightwater-run-5.json")
    c10 = next(c for c in run.claims if c.id == "C10")
    requirements = run.case_file.requirements  # type: ignore[union-attr]
    [note] = brief_facts_as_notes([c10], run.brief, requirements)
    # The live run tagged "A decision on a second phase will be taken in March" TO CONFIRM.
    r9 = next(r for r in requirements if r.id == "R9")
    assert (note.origin, note.section, note.quote) == ("brief", "client_situation", r9.quote)
    assert note.text == "A decision on a second phase will be taken in March."


# --- 7. A client item that already has its assumption waits for the client ---


def test_the_fixtures_client_items_with_assumptions_are_waiting_for_the_client() -> None:
    from services.revise import waiting_for_client

    # Both live runs listed these as "Not answered by the Revision Editor" in round 2.
    for name, item_id in (("northwind-run-3.json", "C1"), ("brightwater-run-5.json", "C2")):
        run = state(name)
        assert waiting_for_client(run.tracker, run.claims) == {item_id}
        assert item_id in run.revisions[1].not_answered


# --- 10. The Report banner names the open decisions when several kinds of items are open ---


def test_the_banner_says_the_open_decisions_hold_it_back_even_after_a_rise() -> None:
    from domain.report import build_report

    for name, start in (
        ("brightwater-run-5.json", "Draft 1 scored 6.0. After 2 revision rounds it scored 6.2."),
        ("northwind-run-3.json", "Draft 1 scored 5.1. After 2 revision rounds it scored 5.8."),
    ):
        run = state(name)
        tracker = list(flagged(name).values())
        report = build_report(run.model_copy(update={"tracker": tracker}))
        # Both preview runs rose, so the old rule (no rise only) never showed the sentence.
        assert report.headline == f"{start} The open decisions are what hold it back."


def test_only_pricing_open_after_no_rise_still_blames_pricing() -> None:
    from domain.report import headline

    run = state("brightwater-run-5.json")
    pricing = [
        t for t in flagged("brightwater-run-5.json").values() if t.decision_kind == "pricing"
    ]
    flat = [run.rounds[0], run.rounds[0]]
    assert headline(flat, 1, pricing).endswith(
        "The score did not improve; the open pricing decision is what holds it back."
    )
