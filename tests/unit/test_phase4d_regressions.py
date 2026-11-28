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
    for key in (("O3", "C4"), ("C1", "C22"), ("C2", "C23"), ("O2", "C24")):
        assert outcomes[key] == "no_change"
    assert outcomes[("O8", "C4")] == "applied"  # a real rewrite still applies
    answered = {t.id for t in tracker if 2 in t.answered_in}
    assert not answered & {"O3", "C1", "C2"} and "O8" in answered
