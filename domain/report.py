"""The final report (plan sections 7.2 and 8), built by code from the run state.

Every number here comes from code: the seats' scores, the tracker, the cost calculator and the
working-day schedule. The verdict follows section 4.7.
"""

import re

import config
from domain.brief_check import brief_check
from domain.claims import format_date, format_money, normalize_text, same_client_action
from domain.duration import comparison_text, from_case_file, plan_differs, planned_working_days
from domain.loop import average_score, final_verdict
from domain.requirements import coverage_line, coverage_note, distinct, requirement_gaps
from domain.tracker import checklist_text, decision_title
from schemas.board import BoardRound, SeatResult
from schemas.case_file import Requirement
from schemas.revision import (
    BriefCheck,
    KeyNumber,
    MemoRow,
    Report,
    ReportChange,
    ReportDecision,
    StopDecision,
)
from schemas.state import RunState, TrackerItem

TO_CONFIRM = "To confirm"
ACTION_WORDS = {"replace": "Changed", "remove": "Removed", "add": "Added", "assume": "Assumption"}
NO_STOP = StopDecision(stopped=False, reasons=[], lines=[])

NOT_ANSWERED = "Not answered by the Revision Editor"
AVERAGE_LABEL = "Average score, scoring reviewers"
REQUIREMENTS_LABEL = "Requirements from the brief"
NO_COMMON_REVIEWER = "No reviewer answered in both rounds"


def score_text(score: float | None) -> str:
    return "—" if score is None else f"{score:.1f}"


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def answered_scores(board_round: BoardRound) -> dict[str, float]:
    return {
        s.seat_id: s.score for s in board_round.seats if s.kind == "scoring" and s.score is not None
    }


def mean(scores: list[float]) -> float | None:
    return round(sum(scores) / len(scores), config.SCORE_DECIMALS) if scores else None


def like_for_like(rounds: list[BoardRound]) -> tuple[float | None, float | None, int, int]:
    """Draft 1 and final averages over the same scoring seats: those that answered in both
    rounds. Returns both averages, how many seats that is, and how many scoring seats sat."""
    first, last = answered_scores(rounds[0]), answered_scores(rounds[-1])
    if len(rounds) == 1:
        return average_score(rounds[0]), None, len(first), len(first)
    both = [seat for seat in first if seat in last]
    seated = {s.seat_id for r in (rounds[0], rounds[-1]) for s in r.seats if s.kind == "scoring"}
    before = mean([first[s] for s in both])
    after = mean([last[s] for s in both])
    return before, after, len(both), len(seated)


HELD_BACK = "The score did not improve; the open pricing decision is what holds it back."
HELD_BACK_MANY = "The open decisions are what hold it back."
NOT_IMPROVED = "The score did not improve;"


def several_kinds_open(tracker: list[TrackerItem]) -> bool:
    """More than pricing is open: another decision, a client item or an objection."""
    open_items = [t for t in tracker if t.status == "open"]
    decisions = [t for t in open_items if t.decision]
    kinds = {t.decision_kind or "pricing" for t in decisions}
    return bool(decisions) and (kinds != {"pricing"} or len(open_items) > len(decisions))


def headline(
    rounds: list[BoardRound], revisions: int, tracker: list[TrackerItem] | None = None
) -> str:
    """Draft 1 against the final draft, like for like. With several kinds of items open the
    headline says the open decisions hold it back, whether or not the score rose; with only
    the pricing decision open, it says so when the score did not rise."""
    first, last, _, _ = like_for_like(rounds)
    if revisions == 0:
        return f"Draft 1 scored {score_text(first)}. No revision round was run."
    line = (
        f"Draft 1 scored {score_text(first)}. After {plural(revisions, 'revision round')} "
        f"it scored {score_text(last)}."
    )
    tracker = tracker or []
    decision_open = any(t.decision and t.status == "open" for t in tracker)
    # Compared as shown (one decimal): "6.7 then 6.7" did not improve.
    shown = first is not None and last is not None
    flat = shown and round(last, 1) <= round(first, 1)
    if several_kinds_open(tracker):
        many = HELD_BACK_MANY
        line += f" {NOT_IMPROVED} {many[0].lower()}{many[1:]}" if flat else f" {many}"
    elif flat and decision_open:
        line += f" {HELD_BACK}"
    return line


CONFIRM_LEADS = ("confirm with the client:", "confirm that", "confirm")


def restates_brief(action: str, brief: str | None) -> bool:
    """A client item that only repeats a fact the brief states ("Budget is tight this year")
    is a client note, not something to confirm."""
    body = normalize_text(action)
    for lead in CONFIRM_LEADS:
        body = body.removeprefix(normalize_text(lead)).strip()
    return bool(brief) and len(body.split()) >= 3 and body in normalize_text(brief or "")


# A client item that starts with one of these is an instruction: "Secure board approval" is asked
# as "Can you secure board approval?", never "Can you confirm that Secure ...".
ASK_VERBS = (
    "confirm", "state", "set", "define", "provide", "share", "name", "tell", "give", "secure",
    "obtain", "agree", "approve", "send", "add", "explain", "decide", "choose", "sign",
    "allocate", "nominate", "appoint", "assign", "schedule", "book", "review", "check", "list",
    "prepare", "supply", "arrange", "identify", "clarify", "specify", "describe", "document",
)  # fmt: skip


OUR_PART = re.compile(
    rf",?\s+(?:and|or)\s+(?:{re.escape(config.FIRM_NAME)}|we|the plan|the proposal)\b.*$", re.I
)
STARTERS = (*ASK_VERBS, "the", "a", "an", "which", "how", "what", "when", "who", "their", "your")


def as_question(action: str, client: str = "") -> str:
    """A client item as a question to the client: "Confirm which data rules apply." becomes
    "Can you confirm which data rules apply?". A hint naming the client as the subject
    ("<client> confirms the interface, and <the firm> restates the estimate") keeps only the
    client's part: "Can you confirm the interface?". A question stays as it is; a name keeps
    its capital."""
    text = action.strip().rstrip(".").strip()
    if not text or text.endswith("?"):
        return text
    names = [n for n in {client.strip(), client.strip().split(" ")[0]} if n]
    for name in sorted(names, key=len, reverse=True):
        subject = re.match(
            rf"^{re.escape(name)}(?:'s team)?\s+(?:to\s+)?({'|'.join(ASK_VERBS)})s?\b(.*)$",
            text,
            re.I,
        )
        if subject:
            rest = OUR_PART.sub("", subject.group(2)).strip().rstrip(",.")
            return f"Can you {subject.group(1).lower()} {rest}?"
    text = OUR_PART.sub("", text).strip().rstrip(",.")
    text = re.sub(r"^please confirm\s+", "Confirm ", text, flags=re.IGNORECASE)
    first = text.split(" ", 1)[0].lower()
    shown = text[0].lower() + text[1:] if first in STARTERS else text
    if first in ASK_VERBS:
        return f"Can you {shown}?"
    return f"Can you confirm that {shown}?"


def open_conditions(tracker: list[TrackerItem], brief: str | None = None) -> list[str]:
    """Items only the client can confirm, still open: they go to the meeting, each once. A
    note that only repeats the brief is left out."""
    actions: list[str] = []
    for item in tracker:
        if item.kind == "C" and item.status == "open" and not item.decision:
            action = item.resolve_hint or item.text  # what to do, not the complaint
            if restates_brief(action, brief):
                continue
            if not any(same_client_action(action, kept) for kept in actions):
                actions.append(action)
    return actions


def summary(latest: BoardRound, client: str, confirm: list[str]) -> str:
    seats = f"{latest.progress.able} of {latest.progress.total} reviewers can approve."
    if not confirm:
        return seats
    return f"{seats} Confirm {plural(len(confirm), 'thing')} with {client} before the meeting."


def score_number(rounds: list[BoardRound]) -> KeyNumber:
    first, last, both, seated = like_for_like(rounds)
    titles = [s.title for s in rounds[-1].seats if s.kind == "scoring"]
    if len(rounds) > 1 and both == 0:
        return KeyNumber(label=AVERAGE_LABEL, value=score_text(None), note=NO_COMMON_REVIEWER)
    value = score_text(first) if len(rounds) == 1 else f"{score_text(first)} → {score_text(last)}"
    note = ", ".join(titles)
    if len(rounds) > 1 and both < seated:
        note += f" ({both} of {seated} reviewers answered in both rounds)"
    return KeyNumber(label=AVERAGE_LABEL, value=value, note=note)


def fixed_number(tracker: list[TrackerItem], brief: str | None = None) -> KeyNumber:
    objections = [t for t in tracker if t.kind == "O"]
    fixed = sum(t.status == "fixed" for t in objections)
    confirm = len(open_conditions(tracker, brief))
    note = f"+{plural(confirm, 'condition')} to confirm" if confirm else ""
    return KeyNumber(label="Objections fixed", value=f"{fixed} of {len(objections)}", note=note)


def cost_number(state: RunState) -> KeyNumber:
    estimate = state.estimate
    if estimate is None or not estimate.phases:
        return KeyNumber(label="Cost", value=TO_CONFIRM, note="No day rate is stated")
    total = format_money(estimate.total, estimate.currency)
    if len(estimate.phases) > 1:
        # Several stages: the tile is the total, and its note lists each stage.
        stages = ", ".join(
            f"Stage {p.no} {format_money(p.cost, estimate.currency)}" for p in estimate.phases
        )
        return KeyNumber(label="Cost", value=total, note=stages)
    # One stage: just the cost, with no stage name and no total repeated.
    return KeyNumber(label="Cost", value=total, note=f"{estimate.engineer_days:g} engineer-days")


def go_live_number(state: RunState) -> KeyNumber:
    schedule = state.schedule
    if schedule is None:
        return KeyNumber(label="Go-live", value=TO_CONFIRM, note="The start date is to confirm")
    country = state.case_file.country if state.case_file else ""
    if schedule.holidays_checked:
        note = "Weekends and national public holidays skipped"
    elif country:
        note = f"Weekends skipped. Public holidays were not checked for {country}"
    else:
        note = "Weekends skipped; public holidays not checked yet"

    return KeyNumber(label="Go-live", value=format_date(schedule.go_live), note=note)


def report_changes(state: RunState) -> list[ReportChange]:
    rows = []
    for bid_round in state.revisions:
        for change in bid_round.changes:
            if change.outcome != "applied":
                continue
            text = change.new_text or f"Removed: {change.old_text or ''}".strip()
            rows.append(
                ReportChange(
                    objection_id=change.objection_id,
                    round=bid_round.no,
                    action=ACTION_WORDS[change.action],
                    text=text,
                )
            )
    return rows


def seat_reason(seat: SeatResult, tracker: list[TrackerItem]) -> str:
    """One line per seat for the memo, picked by code from the seat's own words."""
    if seat.status == "not_reviewed":
        return "Did not answer, so this reviewer is not reviewed. Retry the reviewer."
    open_texts = [t.text for t in tracker if t.seat == seat.seat_id and t.status == "open"]
    if seat.kind == "gate":
        gaps = [checklist_text(i) for i in seat.items if i.status not in ("met", "missing")]
        return " ".join(gaps) if gaps else "Every checklist item is met."
    if seat.condition:
        return seat.condition
    if open_texts:
        return open_texts[0]
    rated = [c for c in seat.criteria if c.rating is not None and c.reason]
    return min(rated, key=lambda c: c.rating or 0.0).reason if rated else ""


def memo(latest: BoardRound, tracker: list[TrackerItem]) -> list[MemoRow]:
    return [
        MemoRow(
            seat_id=s.seat_id,
            title=s.title,
            decision=s.decision,
            vote=s.vote,
            outcome=s.outcome,
            score=s.score,
            needed=s.needed,
            reason=seat_reason(s, tracker),
        )
        for s in latest.seats
    ]


def open_decisions(tracker: list[TrackerItem]) -> list[TrackerItem]:
    """Each open decision once; all dates decisions are one (runs stored before they merged
    can hold several)."""
    seen_schedule = False
    kept = []
    for t in tracker:
        if t.status != "open" or not t.decision:
            continue
        if t.decision_kind == "schedule":
            if seen_schedule:
                continue
            seen_schedule = True
        kept.append(t)
    return kept


def decision_details(tracker: list[TrackerItem]) -> list[ReportDecision]:
    """Each open decision once: what to decide, the hint, and the options code wrote."""
    return [
        ReportDecision(
            id=t.id,
            title=decision_title(t),
            text=t.text,
            hint=t.resolve_hint,
            options=list(t.options),
        )
        for t in open_decisions(tracker)
    ]


PLAN_LENGTH_TITLE = "The plan length differs from the brief"
PLAN_LENGTH_OPTIONS = [
    "Plan to the stated duration",
    "Deliver a smaller first release in the shorter plan",
    "Ask the client",
]


def final_checks(state: RunState) -> list[BriefCheck]:
    """The Brief check on the final draft (fixed rules; the statements are not changed here)."""
    if state.case_file is None:
        return []
    return brief_check(
        state.claims, state.case_file, state.brief, state.schedule, state.estimate
    ).checks


def plan_length_decision(state: RunState) -> ReportDecision | None:
    """A plan more than 25 percent off the duration the brief states is not settled: it is a
    decision for us, like the commercial ones."""
    stated = from_case_file(state.case_file)
    planned = planned_working_days(state.schedule, state.estimate, state.claims)
    if stated is None or not plan_differs(planned, stated):
        return None
    return ReportDecision(
        id="plan_length",
        title=PLAN_LENGTH_TITLE,
        text=comparison_text(stated, planned),
        options=list(PLAN_LENGTH_OPTIONS),
    )


def decisions(tracker: list[TrackerItem]) -> list[str]:
    """Each open decision for the firm, by its code-written title (never a seat's hint)."""
    return [decision_title(t) for t in open_decisions(tracker)]


def not_answered(state: RunState) -> list[ReportChange]:
    """Objections the Bid Manager left out in a round and that are still open, each once with
    the last round that left it out."""
    still_open = {t.id: t for t in state.tracker if t.status == "open"}
    rows: dict[str, ReportChange] = {}
    for bid_round in state.revisions:
        for item_id in bid_round.not_answered:
            if item_id in still_open:
                text = still_open[item_id].text
                rows[item_id] = ReportChange(
                    objection_id=item_id, round=bid_round.no, action=NOT_ANSWERED, text=text
                )
    return list(rows.values())


def gaps_of(state: RunState) -> list[Requirement]:
    requirements = state.case_file.requirements if state.case_file else []
    return requirement_gaps(requirements, state.claims)


def requirements_number(state: RunState) -> list[KeyNumber]:
    """ "7 of 8 extracted requirements covered", only when the brief listed any; with a plain
    note when the brief's own count of requirement sentences suggests the list is incomplete."""
    requirements = state.case_file.requirements if state.case_file else []
    line = coverage_line(requirements, state.claims)
    if not line:
        return []
    candidates = state.case_file.requirement_candidates if state.case_file else 0
    note = coverage_note(len(distinct(requirements)[0]), candidates)
    return [KeyNumber(label=REQUIREMENTS_LABEL, value=line, note=note)]


def build_report(state: RunState) -> Report:
    rounds, tracker = state.rounds, state.tracker
    latest = rounds[-1]
    verdict = final_verdict(latest, tracker)
    # The client list, written as questions to the client.
    client = state.case_file.client if state.case_file else "the client"
    confirm = [as_question(a, client) for a in open_conditions(tracker, state.brief)]
    plan = plan_length_decision(state)
    checks = final_checks(state)
    return Report(
        verdict_code=verdict.code,
        verdict=verdict.label,
        headline=headline(rounds, len(state.revisions), tracker),
        summary=summary(latest, client, confirm),
        numbers=[
            score_number(rounds),
            fixed_number(tracker, state.brief),
            cost_number(state),
            go_live_number(state),
            *requirements_number(state),
        ],
        changes=report_changes(state),
        memo=memo(latest, tracker),
        confirm_with_client=confirm,
        stop=state.stop or NO_STOP,
        not_answered=not_answered(state),
        decisions=[*decisions(tracker), *([plan.title] if plan else [])],
        decision_details=[*decision_details(tracker), *([plan] if plan else [])],
        check_before_sending=[
            *(c.text for c in state.claims if c.origin == "commitment"),
            *(c.text for c in checks if not c.passed),
            *state.brief_changes,
        ],
        requirement_gaps=[r.text for r in gaps_of(state)],
        brief_notes=state.case_file.fact_notes if state.case_file else [],
        brief_checks=checks,
    )
