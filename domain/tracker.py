"""The objection tracker (plan section 4.5). Code assigns every id and status.

O items are objections the Bid Manager can fix by changing the proposal; C items are
conditions only the client can confirm (`needs_client`). Gate items that are Not met or Partly
become tracker items too. Unknown claim ids from a model are dropped from the item.
Items start open; Phase 4 marks one fixed only when the seat that raised it re-reads and agrees.
"""

import re
from dataclasses import dataclass
from typing import Literal

import config
from domain.claims import (
    format_money,
    mentions_pricing,
    mentions_schedule,
    normalize_text,
    same_client_action,
)
from domain.seats import FIX_HINTS
from schemas.answers import GateObjection, PreviousState, ScoringObjection
from schemas.board import ChecklistResult
from schemas.claims import Claim
from schemas.common import match_key as criterion_key
from schemas.cost import CostEstimate
from schemas.state import HistoryEntry, TrackerItem

Kind = Literal["O", "C"]
Severity = Literal["blocker", "condition"]
STATUS_WORDS = {"not_met": "not met", "partly": "partly met"}


@dataclass(frozen=True)
class ItemDraft:
    """A tracker item before code gives it an id."""

    seat: str
    kind: Kind
    severity: Severity
    text: str
    item_id: str | None = None
    claim_ids: tuple[str, ...] = ()
    resolve_hint: str = ""
    must: bool = False
    quote: str = ""


def next_tracker_id(tracker: list[TrackerItem], kind: Kind) -> str:
    numbers = [int(t.id[1:]) for t in tracker if t.kind == kind and t.id[1:].isdigit()]
    return f"{kind}{max(numbers, default=0) + 1}"


def content_words(text: str) -> set[str]:
    return {w for w in normalize_text(text).split() if len(w) >= config.CONTENT_WORD_MIN}


def similar_text(first: str, second: str) -> bool:
    """Most content words of the shorter text appear in the other."""
    a, b = content_words(first), content_words(second)
    if not a or not b:
        return normalize_text(first) == normalize_text(second)
    shared = len(a & b)
    return (
        shared >= config.MIN_SHARED_WORDS
        and shared / min(len(a), len(b)) >= config.SIMILAR_TEXT_OVERLAP
    )


def same_target(item: TrackerItem, draft: ItemDraft) -> bool:
    same_claim = bool(draft.claim_ids) and item.claim_ids == list(draft.claim_ids)
    same_line = draft.item_id is not None and item.item_id == draft.item_id
    return same_claim or same_line


def objection_words(text: str, hint: str) -> set[str]:
    words = normalize_text(f"{text} {hint}").split()
    return {w for w in words if w not in config.OBJECTION_STOPWORDS}


def same_seat_same_target(item: TrackerItem, draft: ItemDraft) -> bool:
    """One seat raising its objection on the same claims again, in other words: their words
    share at least config.SAME_TARGET_SIMILARITY of the smaller word set."""
    if item.seat != draft.seat or not draft.claim_ids or item.claim_ids != list(draft.claim_ids):
        return False
    one = objection_words(item.text, item.resolve_hint)
    two = objection_words(draft.text, draft.resolve_hint)
    if not one or not two:
        return False
    return len(one & two) / min(len(one), len(two)) >= config.SAME_TARGET_SIMILARITY


def about_budget_period(text: str, hint: str) -> bool:
    """The objection is about the client's budget period ("approved for this quarter only"):
    the client says which dates it covers."""
    words = f"{text} {hint}".lower().replace("’", "'")
    if any(phrase in words for phrase in config.BUDGET_PERIOD_PHRASES):
        return True
    period = any(w in words for w in config.BUDGET_PERIOD_WORDS)
    return period and any(w in words for w in config.BUDGET_MONEY_WORDS)


def about_schedule(text: str, hint: str) -> bool:
    """The objection is about the dates (schedule, peak, go-live), not a budget period."""
    dated = mentions_schedule(text) or mentions_schedule(hint)
    return dated and not about_budget_period(text, hint)


def same_client_item(item: TrackerItem, draft: ItemDraft) -> bool:
    """Two client-only items, from any reviewers, that ask for the same thing: they point at a
    shared claim, or their words overlap by config.CLIENT_ITEM_OVERLAP of the smaller set.
    Checklist lines keep their own rule (a different line is never the same item)."""
    if draft.kind != "C" or item.kind != "C" or draft.item_id or item.item_id:
        return False
    if set(draft.claim_ids) & set(item.claim_ids):
        return True
    filler = set(config.CLIENT_ACTION_STOPWORDS)  # "confirm", "client": every ask has them
    one = objection_words(item.text, item.resolve_hint) - filler
    two = objection_words(draft.text, draft.resolve_hint) - filler
    if not one or not two:
        return False
    return len(one & two) / min(len(one), len(two)) >= config.CLIENT_ITEM_OVERLAP


def draft_is_pricing(draft: ItemDraft) -> bool:
    return mentions_pricing(draft.text) or mentions_pricing(draft.resolve_hint)


def repeated_item(tracker: list[TrackerItem], draft: ItemDraft) -> TrackerItem | None:
    """The item this draft repeats, compared with every item of any kind, status or seat.

    Pricing-model objections are one decision, so they all match each other. A seat's own
    checklist line or claim matches its item. Otherwise most content words in common (the
    `similar_text` overlap) is a match. Client-only items with the same normalized text match too.
    """
    pricing = draft_is_pricing(draft)
    schedule = about_schedule(draft.text, draft.resolve_hint) and not pricing
    for item in tracker:
        if pricing and (item.decision_kind == "pricing" or asks_terms_change(item)):
            return item
        if schedule and (
            item.decision_kind == "schedule" or about_schedule(item.text, item.resolve_hint)
        ):
            return item  # every dates objection is one decision
        if draft.item_id and item.item_id and draft.item_id != item.item_id:
            continue  # two different checklist lines are never the same objection
        own_line = bool(draft.item_id) and item.item_id == draft.item_id
        own_client_claim = draft.kind == "C" and same_target(item, draft)
        if item.seat == draft.seat and (own_line or own_client_claim):
            return item
        if same_seat_same_target(item, draft):
            return item  # the same seat's objection on the same claims, reworded
        if normalize_text(item.text) == normalize_text(draft.text) or similar_text(
            item.text, draft.text
        ):
            return item
        if (
            draft.kind == "C"
            and item.kind == "C"
            and same_client_action(item.resolve_hint or item.text, draft.resolve_hint or draft.text)
        ):
            return item  # the same thing to confirm, in other words
        if same_client_item(item, draft):
            return item  # the same client question from another reviewer
    return None


def updated_item(item: TrackerItem, draft: ItemDraft) -> TrackerItem:
    """An objection raised again keeps its id. The raising seat's newer wording replaces the
    text; another seat is added to `also_raised_by`. A blocker stays a blocker, and an item that
    was resolved is open again because a seat raised it again."""
    severity = "blocker" if "blocker" in (item.severity, draft.severity) else "condition"
    update: dict[str, object] = {
        "severity": severity,
        "must": item.must or draft.must,
        "status": "open",
    }
    if draft.seat == item.seat:
        update["text"] = draft.text
        update["resolve_hint"] = draft.resolve_hint or item.resolve_hint
    elif draft.seat not in item.also_raised_by:
        update["also_raised_by"] = [*item.also_raised_by, draft.seat]
    return item.model_copy(update=update)


def add_items(
    tracker: list[TrackerItem], drafts: list[ItemDraft], round_no: int
) -> list[TrackerItem]:
    """Append items in order, each with the next free id of its kind. An objection raised again,
    by any seat in any round, updates the existing item instead of opening a new one."""
    added = list(tracker)
    for draft in drafts:
        repeat = repeated_item(added, draft)
        if repeat is not None:
            added = [updated_item(t, draft) if t.id == repeat.id else t for t in added]
            continue
        added.append(
            TrackerItem(
                id=next_tracker_id(added, draft.kind),
                seat=draft.seat,
                kind=draft.kind,
                severity=draft.severity,
                item_id=draft.item_id,
                claim_ids=list(draft.claim_ids),
                text=draft.text,
                resolve_hint=draft.resolve_hint,
                must=draft.must,
                quote=draft.quote,
                raised_round=round_no,
            )
        )
    return added


def asks_terms_change(item: TrackerItem) -> bool:
    """The objection names a pricing model (config.PRICING_PHRASES) in its text or hint."""
    return mentions_pricing(item.text) or mentions_pricing(item.resolve_hint)


def pricing_options(contract_type: str | None, estimate: CostEstimate | None) -> list[str]:
    """The options for a pricing decision, written by code from the contract type and the locked
    estimate. No model writes them."""
    amount = (
        f"at {format_money(estimate.total, estimate.currency)}"
        if estimate is not None
        else "(amount to agree)"
    )
    cap = f"Time and materials with a not-to-exceed cap {amount}"
    if contract_type == "fixed":
        return ["Keep the fixed price", cap]
    keep = (
        "Keep time and materials" if contract_type == "tm" else "Keep the current commercial model"
    )
    return [keep, cap, "Fixed price for the same scope"]


DecisionKind = Literal["pricing", "schedule", "locked"]


def locked_kind(item: TrackerItem, claims: list[Claim]) -> DecisionKind:
    """A decision about a locked claim is about the dates when the objection or the claim is
    (config.SCHEDULE_PHRASES, or a timeline claim); otherwise about another locked fact."""
    targets = [c for c in claims if c.id in item.claim_ids]
    dated = any(c.section == "timeline" for c in targets)
    about_dates = mentions_schedule(item.text) or mentions_schedule(item.resolve_hint)
    return "schedule" if dated or about_dates else "locked"


def all_locked(item: TrackerItem, claims: list[Claim]) -> bool:
    """Every claim the objection points to is a locked calculated claim."""
    by_id = {c.id: c for c in claims}
    targets = [by_id[i] for i in item.claim_ids if i in by_id]
    return bool(targets) and len(targets) == len(item.claim_ids) and all(c.locked for c in targets)


def decision_options(
    kind: DecisionKind, contract_type: str | None, estimate: CostEstimate | None
) -> list[str]:
    if kind == "pricing":
        return pricing_options(contract_type, estimate)
    return list(config.SCHEDULE_OPTIONS if kind == "schedule" else config.LOCKED_OPTIONS)


def locked_title(item: TrackerItem, claims: list[Claim] | None) -> str:
    """A locked-fact decision names its subject, from the section of the locked claim."""
    sections = [c.section for c in claims or [] if c.id in item.claim_ids]
    for section in sections:
        if section in config.LOCKED_SUBJECTS:
            return config.LOCKED_SUBJECTS[section]
    return config.DECISION_TITLES["locked"]


def as_decision(
    item: TrackerItem, kind: DecisionKind, options: list[str], claims: list[Claim] | None = None
) -> TrackerItem:
    title = locked_title(item, claims) if kind == "locked" else config.DECISION_TITLES[kind]
    update = {
        "decision": True,
        "decision_kind": kind,
        "decision_title": title,
        "status": "open",
        "options": options,
    }
    return item.model_copy(update=update)


def decision_title(item: TrackerItem) -> str:
    """The code-written title that leads the Report. A decision stored before kinds existed
    was always about pricing."""
    if item.decision_title:
        return item.decision_title
    kind = item.decision_kind or ("pricing" if asks_terms_change(item) else "locked")
    return config.DECISION_TITLES[kind]


def flag_decisions(
    tracker: list[TrackerItem],
    contract_type: str | None,
    estimate: CostEstimate | None = None,
    claims: list[Claim] | None = None,
    dated_peak: bool = True,
) -> list[TrackerItem]:
    """Objections about the pricing model become decisions for the firm, whatever their kind
    (O or C) and whichever seat raised them. So does any objection whose claims are all locked
    calculated claims: no statement can change a figure code computed. The Bid Manager never
    gets a decision to change, and a decision is never resolved by an assumption: it stays open
    until the firm decides. Each carries the options code writes for its kind."""
    flagged = []
    for t in tracker:
        kind: DecisionKind | None = None
        if asks_terms_change(t):
            kind = "pricing"
        elif about_budget_period(t.text, t.resolve_hint):
            t = budget_question(t)  # the client answers it: never a dates decision
        elif about_schedule(t.text, t.resolve_hint):
            kind = "schedule"  # whatever kind the seat gave
        elif claims is not None and all_locked(t, claims):
            kind = locked_kind(t, claims)
        if kind == "schedule" and not dated_peak:
            # No peak with a month or a date in the brief: the dates options would plan around
            # nothing, so the client is asked which dates are busiest instead.
            t, kind = busy_dates_question(t), None
        if kind is not None and (not t.decision or not t.options or t.decision_kind != kind):
            t = as_decision(t, kind, decision_options(kind, contract_type, estimate), claims)
        flagged.append(t)
    return flagged


PEAK_DATE = re.compile(
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\b"
    r"|\b\d{1,2}[/.-]\d{1,2}\b|\b\d{4}-\d{2}-\d{2}\b",
)


def has_dated_peak(case_file: object) -> bool:
    """The case file has a peak, with the brief's words, that name a month or a date."""
    peak = getattr(case_file, "peak", None)
    quote = getattr(case_file, "peak_quote", None) or ""
    return bool(peak) and bool(quote) and PEAK_DATE.search(quote) is not None


def busy_dates_question(item: TrackerItem) -> TrackerItem:
    """A dates objection without a dated peak: a question for the client, never a decision."""
    return item.model_copy(
        update={
            "kind": "C",
            "decision": False,
            "decision_kind": None,
            "decision_title": "",
            "options": [],
            "resolve_hint": config.BUSY_DATES_QUESTION,
        }
    )


def budget_question(item: TrackerItem) -> TrackerItem:
    """A budget-period objection stays "Ask the client", with the question code writes."""
    return item.model_copy(
        update={
            "kind": "C",
            "decision": False,
            "decision_kind": None,
            "decision_title": "",
            "options": [],
            "resolve_hint": config.BUDGET_PERIOD_QUESTION,
        }
    )


def unaddressed_blockers(tracker: list[TrackerItem]) -> list[str]:
    """Open fixable blockers and must-have gate items no applied change has answered yet.
    Decisions for the firm are left out: no proposal change can settle them."""
    return [
        t.id
        for t in tracker
        if t.kind == "O"
        and t.status == "open"
        and not t.decision
        and (t.severity == "blocker" or t.must)
        and not t.answered_in
    ]


def kind_of(needs_client: bool) -> Kind:
    return "C" if needs_client else "O"


def needs_client_fact(text: str, hint: str) -> bool:
    words = f"{text} {hint}".lower()
    return any(phrase in words for phrase in config.CLIENT_FACT_PHRASES)


def scoring_kind(objection: ScoringObjection) -> Kind:
    """A client-only objection whose hint is an instruction to us ("State ...", "Provide ...")
    and needs no client fact is ours to fix: kind O. It stays C only when it asks the client
    for something (a budget figure, data rules, a contact, a decision date)."""
    if not objection.needs_client:
        return "O"
    first = objection.resolve_hint.strip().split(" ", 1)[0].lower().strip(",.:")
    ours = first in config.INSTRUCTION_VERBS
    if ours and not needs_client_fact(objection.text, objection.resolve_hint):
        return "O"
    return "C"


def scoring_drafts(
    seat_id: str, objections: list[ScoringObjection], claim_ids: set[str]
) -> list[ItemDraft]:
    return [
        ItemDraft(
            seat=seat_id,
            kind=scoring_kind(o),
            severity=o.severity,
            text=o.text.strip(),
            claim_ids=(o.claim_id,) if o.claim_id in claim_ids else (),
            resolve_hint=o.resolve_hint.strip(),
        )
        for o in objections
        if o.text.strip()
    ]


def gate_kind(item_id: str, objection: GateObjection | None) -> Kind:
    """Our own terms (config.OWN_TERMS_ITEMS) are always fixable by the proposal: kind O,
    whatever the seat said. Other lines follow the seat's needs_client."""
    if item_id in config.OWN_TERMS_ITEMS:
        return "O"
    return kind_of(objection.needs_client if objection else False)


def gate_drafts(
    seat_id: str,
    items: list[ChecklistResult],
    objections: list[GateObjection],
    tracker: list[TrackerItem] | None = None,
) -> list[ItemDraft]:
    """One item per checklist line that is not met or partly met. The seat's own objection
    gives the wording; without one, code writes it. Objections on met or unknown items are
    ignored, and a line that already has an open item of this seat gets no second one."""
    already_open = {t.item_id for t in open_items(tracker or [], seat_id) if t.item_id}
    by_item: dict[str, GateObjection] = {}
    for objection in objections:
        by_item.setdefault(criterion_key(objection.item_id), objection)
    drafts = []
    for item in items:
        if item.status in ("met", "missing") or item.id in already_open:
            continue
        objection = by_item.get(item.id) or by_item.get(criterion_key(item.label))
        said = objection.text.strip() if objection and objection.text.strip() else ""
        fix = FIX_HINTS.get(item.id, "")
        # The registry's fix is what the item says and asks for; the seat's words stay as the quote.
        drafts.append(
            ItemDraft(
                seat=seat_id,
                kind=gate_kind(item.id, objection),
                severity="blocker" if item.must and item.status == "not_met" else "condition",
                text=f"{fix}." if fix else (said or checklist_text(item)),
                item_id=item.id,
                resolve_hint=f"{fix}." if fix else checklist_hint(item),
                must=item.must,
                quote=said or item.reason.strip(),
            )
        )
    return drafts


def checklist_text(item: ChecklistResult) -> str:
    """A gate item in the seat's own words: "Access control: <the seat's reason>"."""
    reason = item.reason.strip().rstrip(".")
    return f"{item.label}: {reason}." if reason else f"{item.label}: {STATUS_WORDS[item.status]}."


def checklist_hint(item: ChecklistResult) -> str:
    """What would resolve a gate item, from the seat's own reason, for the Bid Manager."""
    reason = item.reason.strip().rstrip(".")
    label = item.label[0].lower() + item.label[1:]
    if reason:
        return f"Add {label} as the reviewer described: {reason}."
    return f"Add {label} to the proposal so the reviewer can mark it met."


def open_items(tracker: list[TrackerItem], seat_id: str) -> list[TrackerItem]:
    return [t for t in tracker if t.seat == seat_id and t.status == "open"]


# A gate's checklist answer for the line an item is about counts as its re-read of that item
# when its `previous` list leaves the item out.
CHECKLIST_STATES = {"met": "resolved", "partly": "partly", "not_met": "open"}


def reread_states(
    tracker: list[TrackerItem],
    seat_id: str,
    previous: list[PreviousState],
    checklist: list[ChecklistResult] | None = None,
) -> dict[str, str]:
    """What the raising seat said about each of its own open items after re-reading.

    Ids of other seats' items and unknown ids are ignored: only the seat that raised an item
    can fix it. A missing checklist line says nothing."""
    own = {t.id: t for t in open_items(tracker, seat_id)}
    states = {p.id: p.state for p in previous if p.id in own}
    by_line = {c.id: c.status for c in checklist or []}
    for item_id, item in own.items():
        line_status = by_line.get(item.item_id or "")
        if item_id not in states and line_status in CHECKLIST_STATES:
            states[item_id] = CHECKLIST_STATES[line_status]
    return states


def apply_reread(
    tracker: list[TrackerItem], states: dict[str, str], round_no: int
) -> list[TrackerItem]:
    """Record each re-read in the item's history. Only "resolved" fixes an item."""
    updated = []
    for item in tracker:
        state = states.get(item.id)
        if state is None:
            updated.append(item)
            continue
        history = [*item.history, HistoryEntry(round=round_no, state=state)]  # type: ignore[arg-type]
        # A decision stays open: only the firm can settle it, never a re-read of the draft.
        status = "fixed" if state == "resolved" and not item.decision else "open"
        updated.append(item.model_copy(update={"history": history, "status": status}))
    return updated


def mark_answered(tracker: list[TrackerItem], ids: set[str], bid_round: int) -> list[TrackerItem]:
    """The Bid Manager answered these items. That is shown as "answered", never as "fixed"."""
    return [
        t.model_copy(update={"answered_in": [*t.answered_in, bid_round]}) if t.id in ids else t
        for t in tracker
    ]
