"""Phase 10c regressions from the gateway Northwind runs (tests/fixtures/northwind-claude-run*.json,
model fields tier names only). No live model calls."""

import json
import re
from pathlib import Path

from domain.tracker import ItemDraft, add_items
from schemas.state import RunState

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def state(name: str) -> RunState:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def replayed_tracker(name: str) -> list:
    """The run's objections as the board raised them, round by round, through today's code."""
    rounds: dict[int, list[ItemDraft]] = {}
    for t in state(name).tracker:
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
    tracker: list = []
    for round_no, drafts in sorted(rounds.items()):
        tracker = add_items(tracker, drafts, round_no)
    return tracker


# --- 2. Client items from different reviewers about the same thing are one item ---


def test_northwind_the_interface_client_items_merge_across_reviewers() -> None:
    run = state("northwind-claude-run-2.json")
    on_interface = [t for t in run.tracker if t.kind == "C" and t.claim_ids == ["C15"]]
    # The live run kept the CFO's and the Enterprise Architect's interface questions apart.
    assert [t.seat for t in on_interface] == ["cfo", "enterprise_architect"]
    tracker = replayed_tracker("northwind-claude-run-2.json")
    merged = [t for t in tracker if t.kind == "C" and t.claim_ids == ["C15"]]
    assert [(t.seat, t.also_raised_by) for t in merged] == [("cfo", ["enterprise_architect"])]
    assert (
        len([t for t in tracker if t.kind == "C"])
        == len([t for t in run.tracker if t.kind == "C"]) - 1
    )


def test_client_items_with_no_shared_claim_or_words_stay_apart() -> None:
    first = ItemDraft(
        seat="cfo", kind="C", severity="condition", text="Budget figure unknown.",
        resolve_hint="Confirm the approved budget figure.", claim_ids=("C3",),
    )  # fmt: skip
    other = ItemDraft(
        seat="vp_director", kind="C", severity="condition", text="Pilot staff unknown.",
        resolve_hint="Confirm who joins the pilot.", claim_ids=("C9",),
    )  # fmt: skip
    assert len(add_items([], [first, other], 1)) == 2


# --- 3. Our own items are never answered with a "Confirm with the client" line ---


def test_northwind_a_client_line_on_our_own_item_is_refused() -> None:
    from domain.revision import apply_bid_changes
    from schemas.answers import Change

    run = state("northwind-claude-run-2.json")
    first = run.revisions[0]
    recorded = next(c for c in first.changes if c.objection_id == "O5" and c.action == "replace")
    # The live run applied this line to our own item O5 (data protection).
    assert recorded.new_text.startswith("Confirm with the client:")  # type: ignore[union-attr]
    o5 = next(t for t in run.tracker if t.id == "O5")
    tracker = [o5.model_copy(update={"status": "open", "answered_in": []})]
    as_text = Change(objection_id="O5", action="add", text=recorded.new_text or "")
    as_assume = Change(objection_id="O5", action="assume", text=recorded.new_text or "")
    _, applied, _ = apply_bid_changes(run.claims, tracker, [as_text, as_assume], 1, run.brief)
    assert [c.outcome for c in applied] == ["ours_to_answer", "ours_to_answer"]


# --- 4. An unclear deal size defaults to large, recorded as assumed by code ---


def test_northwind_unclear_seniority_defaults_to_large_and_is_recorded() -> None:
    from agents.business_analyst import describe
    from services.discover import with_assumed_seniority

    run = state("northwind-claude-run-2.json")
    flags = run.case_file.flags  # type: ignore[union-attr]
    # The gateway runs left the deal size unclear.
    assert flags.seniority is None
    assumed = with_assumed_seniority(flags)
    assert (assumed.seniority, assumed.assumed) == ("large", ["seniority"])
    stated = with_assumed_seniority(
        flags.model_copy(update={"seniority": "small", "assumed": ["x"]})
    )
    assert (stated.seniority, stated.assumed) == ("small", [])  # only code writes `assumed`
    case_file = run.case_file.model_copy(update={"flags": assumed})  # type: ignore[union-attr]
    step = next(s for s in run.steps if s.agent == "business_analyst")
    summary = describe(step, case_file, 0, 100).summary
    assert summary.endswith("The deal size was unclear, so code assumed a large deal.")
    assert "set 5 context flags" in summary


# --- 5. Code-written text uses display names, never internal ones ---


INTERNAL = re.compile(r"\b(Bid Manager|Proposal Manager|seats?|claims?|gates?)\b", re.I)


def test_stop_lines_labels_and_reasons_use_display_names() -> None:
    from agents.bid_manager import REFUSALS
    from agents.registry import get_agent
    from domain.errors import GateNotReviewed
    from domain.loop import STOP_LINES
    from domain.report import NOT_ANSWERED

    assert STOP_LINES["max_rounds"] == "The limit of Revision Editor rounds was reached."
    texts = [*STOP_LINES.values(), *REFUSALS.values(), NOT_ANSWERED, GateNotReviewed.message]
    texts += [get_agent("bid_manager").label, get_agent("proposal_manager").label]
    assert [t for t in texts if INTERNAL.search(t)] == []


def test_the_report_numbers_and_summary_use_display_names() -> None:
    from domain.report import build_report

    report = build_report(state("northwind-claude-run-2.json"))
    words = [report.summary, report.headline, *(n.label for n in report.numbers)]
    words += [n.note for n in report.numbers]
    assert [w for w in words if INTERNAL.search(w)] == []


# --- 6. "Phase N" in our own statements means a delivery stage ---


def test_northwind_our_phase_numbers_become_stages_and_the_brief_stays() -> None:
    from domain.claims import clean_statements

    run = state("northwind-claude-run-2.json")
    ours = [c for c in run.claims if c.origin != "brief" and "Phases 1 to 3" in c.text]
    # The live run's editor wrote "... payment milestones for Phases 1 to 3."
    assert ours
    cleaned = {c.id: c.text for c in clean_statements(run.claims)}
    for claim in ours:
        assert "Stages 1 to 3" in cleaned[claim.id] and "Phase" not in cleaned[claim.id]
    brief = run.claims[0].model_copy(
        update={"origin": "brief", "text": "Phase 2 is the client's own word.", "quote": "x"}
    )
    note = run.claims[0].model_copy(
        update={"origin": "proposal", "text": "A decision on a second phase is due in March."}
    )
    [kept_brief, kept_note] = clean_statements([brief, note])
    assert kept_brief.text == "Phase 2 is the client's own word."
    assert kept_note.text == "A decision on a second phase is due in March."


def test_stage_words_cover_single_ranges_and_lists() -> None:
    from domain.claims import stage_words

    assert stage_words("Phase 1 delivers the page; phase 2 adds alerts.") == (
        "Stage 1 delivers the page; stage 2 adds alerts."
    )
    assert stage_words("We will invoice Phases 1, 2 and 3 separately.") == (
        "We will invoice Stages 1, 2 and 3 separately."
    )
