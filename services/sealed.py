"""Signed stages: each stage checks the run state it receives and returns the next state, sealed.

The browser keeps the returned token (the state's `seal`) and sends exactly that back with the
next request; the server reads the state from the token, so the server decides what the state
holds after every stage. The merges below are the ones the browser used to make. A refusal is
logged as one line with a reason code and the token's size, never the state or the secret.
"""

import logging
from datetime import date

import config
from domain.errors import StateRefused, StateSecretMissing
from domain.sealing import may_follow, open_token, sealed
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
# Fields a page may also send beside the token: when they disagree with it, the token belongs
# to another run. Other fields are ignored (the token is what counts).
RUN_FIELDS = ("run_id", "brief")


def signing_warning() -> str:
    """The one line logged at startup about the signing key, or "" when all is in order."""
    if config.on_vercel():
        return "" if config.state_secret_ok() else "STATE_SECRET is not set: live runs answer 503."
    if config.state_signing_off():
        return "STATE_SIGNING is off: run states are not signed (local only)."
    if not config.configured_state_secret():
        return "STATE_SECRET is not set: a fixed development key signs run states (local only)."
    if not config.state_secret_ok():
        return f"STATE_SECRET is shorter than {config.STATE_SECRET_MIN_CHARS} characters."
    return ""


def log_signing_status() -> None:
    line = signing_warning()
    if line:
        log.warning(line)


def require_signing() -> None:
    """Runs before every stage that seals or checks a state, before any model call: on Vercel
    without a usable STATE_SECRET nothing can be signed, so the stage answers 503."""
    if config.on_vercel() and not config.state_secret_ok():
        log.warning("refused a stage: reason=secret_not_set")
        raise StateSecretMissing()


def secret() -> bytes:
    return config.state_secret()


def refuse(reason: str, state: RunState, parts: tuple[int, ...] = ()) -> StateRefused:
    """One log line: the reason code and sizes only. For a bad signature, where the cause is
    not known, the names and lengths of the seal's inputs too (never their values)."""
    line = f"refused a run state: reason={reason} size={len(state.seal.encode())} bytes"
    if reason == "bad_signature" and len(parts) == 3:
        line += (
            f" inputs: version={parts[0]} chars, payload={parts[1]} chars, mac={parts[2]} chars,"
            f" secret={len(secret())} bytes"
        )
    log.warning(line)
    return StateRefused(reason)


def checked(state: RunState, request: str) -> RunState:
    """The state this request may use: read from its token and checked, or refused when the
    token was changed, signed with another key, belongs to another run, or this stage cannot
    follow it. Without a key (STATE_SIGNING=off, local only) the state is taken as sent."""
    key = secret()
    if key:
        opened = open_token(state.seal, key)
        if opened.state is None:
            raise refuse(opened.reason or "malformed", state, opened.parts)
        sent = state
        state = opened.state
        for field in RUN_FIELDS:
            given = getattr(sent, field)
            if field in sent.model_fields_set and given and given != getattr(state, field):
                raise refuse("state_mismatch", sent)
    if (key or state.stage is not None) and not may_follow(request, state.stage):
        raise refuse("stage_order", state)
    return state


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
    state = checked(state, "draft")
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
            "brief_checks": drafted.brief_checks,
            "brief_changes": drafted.brief_changes,
        }
    )
    return drafted.model_copy(update={"state": stage_state(after, "draft")})


async def sealed_board(state: RunState, runtime: Runtime) -> BoardResponse:
    state = checked(state, "board")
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
    state = checked(state, "retry_seat")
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
    state = checked(state, "revise")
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
            "brief_checks": body.brief_checks,
            "brief_changes": [*state.brief_changes, *body.brief_changes],
        }
    )
    return body.model_copy(update={"state": stage_state(after, "revise")})


def sealed_report(state: RunState) -> ReportResponse:
    state = checked(state, "report")
    return report(state)
