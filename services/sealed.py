"""Signed stages: each stage checks the run state it receives and returns the next state, sealed.

The browser keeps the returned state and sends exactly that back with the next request, so the
server decides what the state holds after every stage; the merges below are the ones the
browser used to make. Without STATE_SECRET nothing is sealed or checked, and a plain warning is
logged once.
"""

import logging
from datetime import date

import config
from domain.errors import StateRefused
from domain.sealing import may_follow, seal_holds, sealed
from llm.client import Runtime
from schemas.requests import DiscoverRequest
from schemas.responses import (
    BoardResponse,
    DiscoverResponse,
    DraftResponse,
    ReportResponse,
    RevisionResponse,
)
from schemas.state import RunState
from services.board import retry_seat, review
from services.discover import discover
from services.draft import draft
from services.report import report
from services.revise import revise

log = logging.getLogger("boardroom")
_warned = False


def secret() -> bytes:
    """The signing key. Empty means unsigned states, with one plain warning in the log."""
    global _warned
    value = config.state_secret()
    if not value and not _warned:
        log.warning("STATE_SECRET is not set: run states are not signed.")
        _warned = True
    return value


def checked(state: RunState, request: str) -> None:
    """Refuse a state that was changed, signed with another secret, or that this stage cannot
    follow. Only the reason's kind is logged, never the state."""
    key = secret()
    if key and not seal_holds(state, key):
        log.warning("refused a run state: seal does not hold")
        raise StateRefused()
    if (key or state.stage is not None) and not may_follow(request, state.stage):
        log.warning("refused a run state: stage order")
        raise StateRefused()


def stage_state(state: RunState, stage: str) -> RunState:
    return sealed(state.model_copy(update={"stage": stage}), secret())


async def sealed_discover(
    request: DiscoverRequest, runtime: Runtime, mode: config.RunMode, today: date
) -> DiscoverResponse:
    found = await discover(request, runtime, mode, today)
    first = RunState(
        run_id=found.run_id,
        mode=found.mode,
        brief=found.brief,
        case_file=found.case_file,
        flags=found.flags,
        board_plan=found.board_plan,
        steps=found.steps,
    )
    return found.model_copy(update={"state": stage_state(first, "discover")})


async def sealed_draft(state: RunState, runtime: Runtime, today: date) -> DraftResponse:
    checked(state, "draft")
    drafted = await draft(state, runtime, today)
    after = state.model_copy(
        update={
            "design": drafted.design,
            "estimate": drafted.estimate,
            "schedule": drafted.schedule,
            "claims": drafted.claims,
            "draft_no": drafted.draft_no,
            "rounds": [],
            "tracker": [],
            "revisions": [],
            "stop": None,
            "verdict": None,
            "steps": [*(s for s in state.steps if s.stage < 2), *drafted.steps],
        }
    )
    return drafted.model_copy(update={"state": stage_state(after, "draft")})


async def sealed_board(state: RunState, runtime: Runtime) -> BoardResponse:
    checked(state, "board")
    board = await review(state, runtime)
    after = state.model_copy(
        update={
            "rounds": [board.round],
            "tracker": board.tracker,
            "verdict": board.verdict.code,
            "stop": board.stop,
            "revisions": [],
            "steps": [*(s for s in state.steps if s.stage < 3), *board.steps],
        }
    )
    return board.model_copy(update={"state": stage_state(after, "board")})


async def sealed_retry_seat(state: RunState, seat_id: str, runtime: Runtime) -> BoardResponse:
    checked(state, "retry_seat")
    board = await retry_seat(state, seat_id, runtime)
    retried = board.steps[0]
    after = state.model_copy(
        update={
            "rounds": [*state.rounds[:-1], board.round],
            "tracker": board.tracker,
            "verdict": board.verdict.code,
            "stop": board.stop,
            "steps": [retried if s.agent == retried.agent else s for s in state.steps],
        }
    )
    return board.model_copy(update={"state": stage_state(after, state.stage or "board")})


async def sealed_revise(state: RunState, round_no: int, runtime: Runtime) -> RevisionResponse:
    checked(state, "revise")
    body = await revise(state, round_no, runtime)
    if body.failed is not None or body.round is None or body.bid_round is None:
        # The round did not complete: the run keeps what it had, its stop line and the steps.
        after = state.model_copy(update={"stop": body.stop, "steps": [*state.steps, *body.steps]})
        return body.model_copy(update={"state": stage_state(after, state.stage or "board")})
    after = state.model_copy(
        update={
            "rounds": [*state.rounds, body.round],
            "revisions": [*state.revisions, body.bid_round],
            "claims": body.claims,
            "draft_no": body.draft_no,
            "tracker": body.tracker,
            "verdict": body.verdict.code,
            "stop": body.stop,
            "steps": [*state.steps, *body.steps],
        }
    )
    return body.model_copy(update={"state": stage_state(after, "revise")})


def sealed_report(state: RunState) -> ReportResponse:
    checked(state, "report")
    return report(state)
