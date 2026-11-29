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
