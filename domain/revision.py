"""One Bid Manager round applied by code (plan section 4.6, Appendix A).

Every change must name an open objection id; anything else is ignored. Calculated claims are
locked, and the client's facts, the commercial terms and the dates are protected, so changing
one is refused: they can only move through an assumption the client confirms. The Bid
Manager's work shows as "answered"; an item is fixed only later, when the seat that raised it
re-reads the new text and agrees.
"""

from typing import cast, get_args

import config
from domain.claims import apply_change, find_claim, says_read_only
from domain.tracker import as_decision, decision_options, locked_kind, mark_answered
from schemas.answers import Change
from schemas.claims import ASSUMPTION_PREFIX, Claim, Section
from schemas.revision import AppliedChange, ChangeOutcome
from schemas.state import TrackerItem

NEEDS_TEXT = ("replace", "add", "assume")


def outcome_of(change: Change, open_items: dict[str, TrackerItem]) -> ChangeOutcome | None:
    """Why a change cannot be applied, or None if code may try it. A C item needs the client,
    so the proposal can only record it as an assumption ("Confirm with the client: ...")."""
    item = open_items.get(change.objection_id)
    if item is None:
        return "unknown_objection"
    if item.decision:
        return "decision"  # pricing is Lumen Works' decision, never the Bid Manager's change
    if item.kind == "C" and change.action != "assume":
        return "client_only"
    if change.action in NEEDS_TEXT and not change.text.strip():
        return "empty"
    return None


def apply_bid_changes(
    claims: list[Claim],
    tracker: list[TrackerItem],
    changes: list[Change],
    bid_round: int,
    brief: str | None = None,
) -> tuple[list[Claim], list[AppliedChange], list[TrackerItem]]:
    """Apply one round's changes. With the brief, a statement may say "read-only" only when the
    brief does."""
    read_only_allowed = brief is None or says_read_only(brief)
    open_now = {t.id: t for t in tracker if t.status == "open"}
    current = claims
    applied: list[AppliedChange] = []
    for change in changes:
        refusal = outcome_of(change, open_now)
        if refusal is not None:
            applied.append(record(change, None, None, refusal))
            continue
        change = one_statement(current, change)
        edits = change.action in ("replace", "remove")
        before = find_claim(current, change.claim_id) if edits else None
        item = open_now[change.objection_id]
        result = apply_change(
            current,
            change,
            objection_section(current, item),
            forced_section(item, change),
            read_only_allowed,
        )
        if result.refused is not None:
            applied.append(record(change, before, None, result.refused))
            if result.refused == "locked" and not item.decision:
                kind = locked_kind(item, current)
                open_now[item.id] = as_decision(item, kind, decision_options(kind, None, None))
            continue
        after = None if change.action == "remove" else changed_claim(result.claims, change, before)
        current = result.claims
        applied.append(record(change, before, after, "applied"))
    decided = {i: t for i, t in open_now.items() if t.decision}
    tracker = [decided.get(t.id, t) if t.status == "open" else t for t in tracker]
    return current, applied, mark_answered(tracker, set(answered_ids(applied)), bid_round)


def one_statement(claims: list[Claim], change: Change) -> Change:
    """One objection, one statement: an objection that already has a statement from an earlier
    change gets that statement edited (same claim id) instead of a second one."""
    if change.action not in ("add", "assume"):
        return change
    own = next((c for c in claims if c.answers == change.objection_id), None)
    if own is None:
        return change
    text = change.text
    if change.action == "assume" and not text.startswith(ASSUMPTION_PREFIX):
        text = ASSUMPTION_PREFIX + text
    return change.model_copy(update={"action": "replace", "claim_id": own.id, "text": text})


def forced_section(item: TrackerItem, change: Change) -> Section | None:
    """For an answer to a checklist-line objection, the section from config.ITEM_SECTIONS: our
    own commitments go to their section, not to Assumptions, whatever the model chose."""
    if change.action not in ("add", "assume") or not item.item_id:
        return None
    section = config.ITEM_SECTIONS.get(item.item_id)
    return cast(Section, section) if section in get_args(Section) else None


def objection_section(claims: list[Claim], item: TrackerItem) -> Section | None:
    """The section of the claim an objection points to: where an added statement belongs when
    the Bid Manager names no section."""
    pointed = next(
        (find_claim(claims, cid) for cid in item.claim_ids if find_claim(claims, cid)), None
    )
    return pointed.section if pointed is not None else None


def changed_claim(claims: list[Claim], change: Change, before: Claim | None) -> Claim | None:
    if change.action == "replace" and before is not None:
        return find_claim(claims, before.id)
    return claims[-1]  # add and assume append the new claim


def record(
    change: Change, before: Claim | None, after: Claim | None, outcome: ChangeOutcome
) -> AppliedChange:
    return AppliedChange(
        objection_id=change.objection_id,
        action=change.action,
        claim_id=(after or before).id if (after or before) else change.claim_id,
        old_text=before.text
        if before is not None and change.action in ("replace", "remove")
        else None,
        new_text=after.text if after is not None else None,
        proposed_text=change.text or None if outcome != "applied" else None,
        outcome=outcome,
    )


def answered_ids(changes: list[AppliedChange]) -> list[str]:
    return sorted({c.objection_id for c in changes if c.outcome == "applied"})
