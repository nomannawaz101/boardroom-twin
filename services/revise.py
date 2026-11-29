"""Stage 4: one Bid Manager round, then one re-vote of every selected seat (plan section 4.6).

Vercel keeps nothing between requests, so each request is one round and the run state travels
in the browser. Code refuses a round that does not follow the last one or comes after the loop
stopped, so there are never more than 3 board votes.
"""

import config
from agents import bid_manager
from domain.brief_check import brief_check
from domain.claims import clean_statements, no_unstated_basis
from domain.errors import (
    PLAIN_REASONS,
    RETRYABLE,
    CallCapReached,
    FailureCause,
    InputBlocked,
    QuotaExhausted,
    StepFailed,
    cause_of,
    plain_message,
)
from domain.loop import final_verdict
from domain.revision import answered_ids, apply_bid_changes
from guards.input import recheck_brief
from guards.output import known_numbers, number_guard, quote_guard
from llm.client import Runtime
from schemas.board import BoardPlan
from schemas.case_file import CaseFile, stated_contract_type
from schemas.claims import Claim
from schemas.responses import RevisionResponse, RoundFailure
from schemas.revision import AppliedChange, BidRound, StopDecision
from schemas.state import RunState, TrackerItem
from schemas.step import StepRecord
from services.board import Draft, TooFewAnswered, decide_stop, require_draft, vote
from services.logs import log_step

NO_BOARD = "The board has not reviewed the draft yet. Please run the board first."
WRONG_ROUND = "That revision round does not follow the last one."
STOPPED = "Code already stopped the revision loop for this run."


def check_round(state: RunState, round_no: int) -> None:
    if not state.rounds:
        raise StepFailed(NO_BOARD)
    if round_no != len(state.revisions) + 1:
        raise InputBlocked(WRONG_ROUND)
    if state.stop is not None and state.stop.stopped:
        raise InputBlocked(STOPPED)
    if decide_stop(state, state.rounds, len(state.revisions), [], state.tracker).stopped:
        raise InputBlocked(STOPPED)


def guard_changed(
    claims: list[Claim], changes: list[AppliedChange], brief: str, state: RunState
) -> list[Claim]:
    """G10 and G9 on what the Bid Manager wrote: an invented quote or number becomes TO CONFIRM.
    Claims that did not change keep the tags the draft stage gave them."""
    changed = {c.claim_id for c in changes if c.outcome == "applied" and c.new_text}
    code_values = [m.model_dump(mode="json") for m in (state.estimate, state.schedule) if m]
    phases = state.estimate.phases if state.estimate else []
    extra = [x for p in phases for x in (p.no, p.engineers, p.days)]
    known = known_numbers(brief, code_values, extra)
    subset = [c for c in claims if c.id in changed]
    checked = number_guard(quote_guard(subset, brief).claims, known).claims
    by_id = {c.id: c for c in checked}
    return [by_id.get(c.id, c) for c in claims]


class RoundFailed(Exception):
    """A revision round that could not complete; the steps it made are kept."""

    def __init__(self, cause: FailureCause, steps: list[StepRecord]) -> None:
        super().__init__(cause)
        self.cause = cause
        # A cause that retrying cannot fix says what happens next ("Please try again later.").
        self.reason = PLAIN_REASONS[cause] if cause in RETRYABLE else plain_message(cause)
        self.steps = steps


def failed_round(state: RunState, round_no: int, failure: RoundFailed) -> RevisionResponse:
    """The run keeps the last completed board round: the loop stops, and the report is built
    from there. Revisions and the Report say which round did not complete and why."""
    line = f"Revision round {round_no} did not complete: {failure.reason}"
    stop = StopDecision(stopped=True, reasons=["failed"], lines=[line])
    return RevisionResponse(
        bid_round=None,
        round=None,
        claims=state.claims,
        draft_no=state.draft_no,
        tracker=state.tracker,
        verdict=final_verdict(state.rounds[-1], state.tracker),
        stop=stop,
        steps=failure.steps,
        failed=RoundFailure(round=round_no, cause=failure.cause, reason=failure.reason),
    )


async def revise(state: RunState, round_no: int, runtime: Runtime) -> RevisionResponse:
    case_file, plan = require_draft(state)
    check_round(state, round_no)
    brief = recheck_brief(state.brief)
    runtime.join_run(state.run_id, state.steps)
    made: list[StepRecord] = []  # the round's steps so far, kept if it cannot complete
    try:
        return await run_round(state, round_no, runtime, case_file, plan, brief, made)
    except RoundFailed as failure:
        return failed_round(state, round_no, failure)
    except (QuotaExhausted, CallCapReached) as stop:  # the run so far is kept; no retry
        failure = RoundFailed(stop.cause or "service_busy", list(made))
        return failed_round(state, round_no, failure)


def waiting_for_client(tracker: list[TrackerItem], claims: list[Claim]) -> set[str]:
    """Open client items that already have an assumption statement in the draft."""
    assumed = {c.answers for c in claims if c.answers and c.origin == "assumption"}
    return {t.id for t in tracker if t.kind == "C" and t.status == "open" and t.id in assumed}


async def run_round(
    state: RunState,
    round_no: int,
    runtime: Runtime,
    case_file: CaseFile,
    plan: BoardPlan,
    brief: str,
    made: list[StepRecord],
) -> RevisionResponse:
    # A client item that already has its assumption waits for the client: the editor is not
    # asked about it again, and it never shows as not answered.
    waiting = waiting_for_client(state.tracker, state.claims)
    open_now = bid_manager.order_open(
        [t for t in state.tracker if t.status == "open" and t.id not in waiting]
    )
    # At most config.EDITOR_MAX_CALLS_PER_ROUND answers this round, the retry included.
    budget = config.EDITOR_MAX_CALLS_PER_ROUND
    manager = await bid_manager.run(
        open_now, state.claims, case_file, plan, runtime, max_replies=budget
    )
    log_step(state.run_id, manager.step)
    made.append(manager.step)
    # An answer whose only fault is a rule check (such as an action its objection kind does not
    # allow) is still read: code refuses those changes one by one.
    answer = manager.answer or manager.unchecked
    if answer is None:
        raise RoundFailed(cause_of(manager.step.error), [manager.step])
    step = manager.step
    asked = [c for c in answer.changes if c.objection_id not in waiting]
    claims, changes, tracker = apply_bid_changes(
        state.claims, state.tracker, asked, round_no, brief
    )
    missing = bid_manager.missing_ids(open_now, changes)
    left = budget - manager.replies
    if missing and left > 0:  # one retry: the unanswered objections, blockers first, and why
        notes = bid_manager.refusal_notes(changes, missing)
        retry = await bid_manager.run(
            open_now,
            claims,
            case_file,
            plan,
            runtime,
            missing=missing,
            refused=notes,
            max_replies=left,
        )
        log_step(state.run_id, retry.step)
        extra_answer = retry.answer or retry.unchecked
        extra = extra_answer.changes if extra_answer is not None else []
        claims, more, tracker = apply_bid_changes(
            claims, tracker, [c for c in extra if c.objection_id in missing], round_no, brief
        )
        changes = [*changes, *more]
        step = bid_manager.merge_steps(step, retry.step)
        made[:] = [step]
        missing = bid_manager.missing_ids(open_now, changes)
    contract = stated_contract_type(case_file.flags.contract_type if case_file.flags else None)
    checked = brief_check(
        clean_statements(no_unstated_basis(guard_changed(claims, changes, brief, state), contract)),
        case_file,
        brief,
        state.schedule,
        state.estimate,
    )
    claims = checked.claims
    draft = Draft(claims=claims, draft_no=state.draft_no + 1, changes=changes)
    try:
        board_round, tracker, seat_steps = await vote(state, draft, tracker, round_no + 1, runtime)
    except TooFewAnswered as error:  # too few seats answered: the round did not complete
        # The plain reason, not the stage message: the reader sees why, in the same words. The
        # seats' steps stay in the run record with the editor's.
        raise RoundFailed(error.cause or "service_busy", [step, *error.steps]) from error
    steps = [bid_manager.describe(step, changes, round_no, missing), *seat_steps]
    return RevisionResponse(
        bid_round=BidRound(
            no=round_no,
            draft_no=draft.draft_no,
            changes=changes,
            answered=answered_ids(changes),
            not_answered=missing,
        ),
        round=board_round,
        claims=claims,
        draft_no=draft.draft_no,
        tracker=tracker,
        verdict=final_verdict(board_round, tracker),
        stop=decide_stop(state, [*state.rounds, board_round], round_no, steps, tracker),
        steps=steps,
        brief_checks=checked.checks,
        brief_changes=checked.removed,
    )
