"""Regressions from the Northwind run and the third Brightwater run (Phase 4d, items 6 to 11).

The fixtures hold what the screens showed. Each test feeds their recorded objections, changes
and claims through today's code and checks what it does now.
"""

import json
from pathlib import Path

from domain.revision import apply_bid_changes
from schemas.answers import Change
from schemas.state import RunState, TrackerItem

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def state(name: str) -> RunState:
    data = load(name)
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def reopened(tracker: list[TrackerItem]) -> list[TrackerItem]:
    return [t.model_copy(update={"status": "open", "answered_in": []}) for t in tracker]


def recorded_changes(run: RunState, round_no: int) -> list[Change]:
    """A round's changes as the Revision Editor sent them. A client item's recorded "replace"
    was its "assume", turned by code into an edit of the item's earlier assumption."""
    bid_round = next(b for b in run.revisions if b.no == round_no)
    return [
        Change(
            objection_id=c.objection_id,
            action="assume" if c.objection_id.startswith("C") else c.action,
            claim_id=c.claim_id if c.action == "replace" and c.objection_id[0] == "O" else None,
            text=c.new_text or c.proposed_text or "",
        )
        for c in bid_round.changes
    ]


def claims_before(run: RunState, round_no: int) -> list:
    """The claims as they stood when a round started: each changed claim's old text back, and
    the claims the round added dropped."""
    bid_round = next(b for b in run.revisions if b.no == round_no)
    old = {}
    for c in bid_round.changes:
        if c.claim_id and c.old_text is not None:
            old.setdefault(c.claim_id, c.old_text)
    added = {c.claim_id for c in bid_round.changes if c.action in ("add", "assume")}
    return [
        claim.model_copy(update={"text": old.get(claim.id, claim.text)})
        for claim in run.claims
        if claim.id not in added
    ]


# --- 6. A replace with the same text is "no change" and answers nothing ---


def test_northwind_same_text_replaces_are_refused_and_answer_nothing() -> None:
    run = state("northwind-run.json")
    changes = recorded_changes(run, 2)
    claims = claims_before(run, 2)
    _, applied, tracker = apply_bid_changes(claims, reopened(run.tracker), changes, 2)
    outcomes = {(c.objection_id, c.claim_id): c.outcome for c in applied}
    # Round 2 of the live run "changed" four statements to the words they already had.
    for key in (("C1", "C22"), ("C2", "C23")):
        assert outcomes[key] == "no_change"
    # Phase 4e: O3 asks for specifications, so rewriting C4 is refused before the same-text check.
    assert outcomes[("O3", "C4")] == "no_deliverable"
    # O2's first change hit the locked go-live: O2 is now a decision (item 7), not an edit.
    assert outcomes[("O2", "C24")] == "decision"
    # Phase 4e: O8 asks for specifications too, so rewriting someone else's claim is refused;
    # it needs an added commitment naming the deliverable.
    assert outcomes[("O8", "C4")] == "no_deliverable"
    answered = {t.id for t in tracker if 2 in t.answered_in}
    assert answered == set()  # every round-2 change was a repeat, a decision or a rewrite


# --- 7. An objection about a locked claim is a decision, with code-written options ---


def test_northwind_a_locked_refusal_makes_the_objection_a_dates_decision() -> None:
    run = state("northwind-run.json")
    first = run.revisions[0]
    claims = claims_before(run, 1)
    tracker = [t for t in reopened(run.tracker) if t.raised_round == 1]
    _, applied, tracker = apply_bid_changes(claims, tracker, recorded_changes(run, 1), 1)
    outcomes = [(c.objection_id, c.outcome) for c in applied]
    # The live run refused O2's replace of the locked timeline, then let an added statement
    # "answer" it. Now the added statement is refused: O2 is a decision for Lumen Works.
    assert ("O2", "locked") in outcomes and ("O2", "decision") in outcomes
    assert ("O2", "applied") not in outcomes
    o2 = next(t for t in tracker if t.id == "O2")
    assert (o2.decision, o2.decision_kind) == (True, "schedule")
    assert o2.options == [
        "Keep the dates",
        "Start later, after the peak",
        "Start earlier, so go-live is before the peak",
    ]
    assert 1 not in o2.answered_in
    assert first.no == 1


def test_objections_on_locked_claims_only_are_decisions_from_the_board() -> None:
    from domain.tracker import flag_decisions

    run = state("northwind-run.json")
    plain = [t.model_copy(update={"decision": False, "options": []}) for t in run.tracker]
    flagged = {t.id: t for t in flag_decisions(plain, "tm", run.estimate, run.claims)}
    for item_id in ("O2", "O7", "O9"):  # all on the locked timeline C17
        assert (flagged[item_id].decision, flagged[item_id].decision_kind) == (True, "schedule")
    assert flagged["O1"].decision_kind == "pricing"
    assert not flagged["O3"].decision  # C4 is an ordinary statement


def test_brightwater_the_locked_go_live_is_a_dates_decision() -> None:
    from domain.tracker import flag_decisions

    run = state("brightwater-run-3.json")
    flagged = {t.id: t for t in flag_decisions(run.tracker, "tm", run.estimate, run.claims)}
    # Phase 4e: C1 says the go-live exceeds the single-quarter budget: a budget-period question
    # for the client, not a dates decision.
    assert (flagged["C1"].kind, flagged["C1"].decision) == ("C", False)


def test_a_locked_cost_or_team_size_gets_the_keep_or_change_options() -> None:
    from domain.tracker import flag_decisions

    run = state("northwind-run.json")
    item = run.tracker[0].model_copy(
        update={
            "id": "O99",
            "text": "Three engineers are too many.",
            "resolve_hint": "Use two engineers.",
            "claim_ids": ["C15"],
            "decision": False,
            "options": [],
        }
    )
    [flagged] = flag_decisions([item], "tm", run.estimate, run.claims)
    assert flagged.decision_kind == "locked"
    assert flagged.options == ["Keep as planned", "Change the plan (Lumen Works decides)"]


def test_the_report_leads_with_a_code_written_decision_title() -> None:
    from domain.report import decision_details
    from domain.tracker import flag_decisions

    run = state("northwind-run.json")
    tracker = flag_decisions(run.tracker, "tm", run.estimate, run.claims)
    titles = {d.id: d.title for d in decision_details(tracker)}
    assert titles["O1"] == "Choose the commercial model"
    assert titles["O2"] == "Choose how to handle the dates"


# --- 8. The same seat's objection on the same claims, reworded in a later round, is one item ---


def drafts_by_round(run: RunState) -> dict[int, list]:
    """The fixture's objections as the board raised them, round by round."""
    from domain.tracker import ItemDraft

    rounds: dict[int, list] = {}
    for t in run.tracker:
        draft = ItemDraft(
            seat=t.seat,
            kind=t.kind,
            severity=t.severity,
            text=t.text,
            item_id=t.item_id,
            claim_ids=tuple(t.claim_ids),
            resolve_hint=t.resolve_hint,
        )
        rounds.setdefault(t.raised_round, []).append(draft)
    return rounds


def test_northwind_the_vp_timeline_objection_is_one_item_across_rounds() -> None:
    from domain.tracker import add_items

    run = state("northwind-run.json")
    tracker: list[TrackerItem] = []
    for round_no, drafts in sorted(drafts_by_round(run).items()):
        tracker = add_items(tracker, drafts, round_no)
    on_timeline = [t for t in tracker if t.seat == "vp_director" and t.claim_ids == ["C17"]]
    # The live run had O2, O7 and O9 for the same VP objection on the locked timeline.
    assert [t.id for t in on_timeline] == ["O2"]
    assert on_timeline[0].text.startswith("The scheduled timeline still runs")  # newest words
    ids = [t.id for t in tracker]
    assert len(ids) == len(run.tracker) - 3  # O7, O9, and O8 (the architect's C4 point again)
    assert "O8" not in ids and "O3" in ids


def test_a_different_seat_or_target_stays_its_own_item() -> None:
    from domain.tracker import ItemDraft, add_items

    first = ItemDraft(
        seat="vp_director", kind="O", severity="blocker", text="Support ends too early.",
        claim_ids=("C17",), resolve_hint="Add evening cover.",
    )  # fmt: skip
    other_seat = ItemDraft(**{**first.__dict__, "seat": "cfo"})
    # Reworded enough that only this rule could match it: shared words, no shared phrase.
    # Not about dates (those all merge into one decision since Phase 4e).
    reworded = {"text": "Cover stops at five.", "resolve_hint": "Add evening cover."}
    other_claim = ItemDraft(**{**first.__dict__, **reworded, "claim_ids": ("C18",)})
    same_claim = ItemDraft(**{**first.__dict__, **reworded})
    tracker = add_items([], [first], 1)
    assert len(add_items(tracker, [other_claim], 2)) == 2
    assert len(add_items(tracker, [same_claim], 2)) == 1
    assert [t.also_raised_by for t in add_items(tracker, [other_seat], 2)] == [["cfo"]]


# --- 9. Each requirement once: repeats from the two answers are dropped, then renumbered ---


def test_brightwater_repeated_requirements_are_dropped_and_coverage_counts_each_once() -> None:
    from domain.requirements import coverage_line, distinct, numbered, requirement_gaps

    run = state("brightwater-run-3.json")
    requirements = run.case_file.requirements  # type: ignore[union-attr]
    kept, alias = distinct(requirements)
    # R9 repeats R2 (the dashboard) and R10 repeats R5 (data stays in the EU).
    assert alias == {"R9": "R2", "R10": "R5"}
    assert [r.id for r in kept] == [f"R{n}" for n in range(1, 9)]
    assert coverage_line(requirements, run.claims) == "8 of 8 extracted requirements covered"
    assert requirement_gaps(requirements, run.claims) == []
    renumbered = numbered([r.model_copy(update={"id": ""}) for r in kept])
    assert [r.id for r in renumbered] == [f"R{n}" for n in range(1, 9)]


def test_the_report_tile_counts_distinct_requirements() -> None:
    from domain.report import build_report

    run = state("brightwater-run-3.json")
    tile = next(n for n in build_report(run).numbers if n.label == "Requirements from the brief")
    assert tile.value == "8 of 8 extracted requirements covered"


# --- 10. A constraint the client stated is a commitment, not a TO CONFIRM assumption ---


def test_brightwater_stated_constraints_covered_only_by_assumptions_are_found() -> None:
    from domain.requirements import assumed_constraints

    run = state("brightwater-run-3.json")
    found = assumed_constraints(run.case_file.requirements, run.claims)  # type: ignore[union-attr]
    # "Confirm with the client: All customer data must stay in the EU." and the named-people
    # access line were TO CONFIRM, though the brief states both.
    assert [r.id for r in found] == ["R5", "R6"]
    # The runbook (R7) was a commitment in Next steps: not flagged.
    assert "R7" not in [r.id for r in found]


# --- 11. OUR COMMITMENT: promises of our own terms, checked before sending ---


def test_northwind_our_own_terms_are_commitments_not_to_confirm() -> None:
    run = state("northwind-run.json")
    claims = claims_before(run, 1)
    tracker = [t for t in reopened(run.tracker) if t.raised_round == 1]
    claims, applied, _ = apply_bid_changes(claims, tracker, recorded_changes(run, 1), 1)
    by_answer = {c.answers: c for c in claims if c.answers}
    # The live run tagged the change request, encryption and access lines TO CONFIRM.
    for item_id in ("O4", "O5", "O6"):
        assert by_answer[item_id].origin == "commitment"
    # What only the client can settle stays TO CONFIRM.
    assert by_answer["C1"].origin == "assumption" and by_answer["C2"].origin == "assumption"


def test_the_report_lists_commitments_to_check_before_sending() -> None:
    from domain.claims import ORIGIN_TAGS
    from domain.report import build_report

    run = state("northwind-run.json")
    promised = [
        c.model_copy(update={"origin": "commitment"}) if c.id in ("C19", "C20") else c
        for c in run.claims
    ]
    report = build_report(run.model_copy(update={"claims": promised}))
    assert report.check_before_sending == [c.text for c in run.claims if c.id in ("C19", "C20")]
    assert ORIGIN_TAGS["commitment"] == "OUR COMMITMENT"


def test_a_drafted_promise_of_our_terms_is_tagged_a_commitment() -> None:
    from domain.claims import tagged
    from schemas.claims import Claim

    promise = Claim(id="C1", section="risks", text="Personal data is encrypted at rest.")
    assert tagged(promise.model_copy(update={"origin": "proposal"})).origin == "commitment"
    fact = Claim(id="C2", section="risks", text="Data is encrypted.", origin="brief")
    assert tagged(fact).origin == "brief"  # the client's own words stay theirs
    ask = Claim(id="C3", section="assumptions", text="Confirm with the client: encryption keys.")
    assert tagged(ask).origin == "assumption"


def test_sign_off_reviewers_are_told_a_commitment_counts_as_stated() -> None:
    from agents.common import read_prompt

    assert "OUR COMMITMENT is a term Lumen Works states" in read_prompt("gate_seat")


def test_a_constraint_in_assumptions_counts_as_assumed_whatever_origin_the_model_gave() -> None:
    # The live Brightwater run: the writer put a stated constraint in Assumptions marked
    # "proposal"; code tagged it TO CONFIRM afterwards, so the retry never ran.
    from domain.requirements import assumed_constraints
    from schemas.case_file import Requirement
    from schemas.claims import DraftClaim

    rule = Requirement(id="R1", text="Data stays in the EU", kind="constraint", quote="in the EU")
    draft = DraftClaim(section="assumptions", text="Data stays in the EU.", origin="proposal")
    draft = draft.model_copy(update={"covers": ["R1"]})
    assert [r.id for r in assumed_constraints([rule], [draft])] == ["R1"]
    scope = draft.model_copy(update={"section": "scope"})
    assert assumed_constraints([rule], [scope]) == []
