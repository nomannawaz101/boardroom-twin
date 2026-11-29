"""The recorded sample run, replayed stage by stage. Pure code: no model, no network.

A recorded run holds the final state and the report. Code rebuilds what each stage answered:
draft 1 (the final statements with each round's changes undone), the tracker as it stood after
each vote (from each item's own history), the steps of each stage and round, and the verdict
of each vote. The page replays these through the same screens as a live run.
"""

from typing import Any

from domain.loop import STOP_LINES, final_verdict
from domain.report import build_report
from schemas.claims import Claim
from schemas.responses import (
    BoardResponse,
    DiscoverResponse,
    DraftResponse,
    InputChecks,
    ReportResponse,
    RevisionResponse,
)
from schemas.revision import StopDecision
from schemas.state import RunState, TrackerItem

GOING_ON = StopDecision(stopped=False, reasons=[], lines=[])


def recorded_state(data: dict[str, Any]) -> RunState:
    return RunState.model_validate(
        {k: v for k, v in data.items() if k not in ("report", "recorded")}
    )


def claims_after(run: RunState, rounds_done: int) -> list[Claim]:
    """The statements after `rounds_done` revision rounds: later rounds' changes undone."""
    claims = list(run.claims)
    for bid_round in reversed(run.revisions[rounds_done:]):
        old: dict[str, str] = {}
        for change in bid_round.changes:
            if change.claim_id and change.old_text is not None:
                old.setdefault(change.claim_id, change.old_text)
        added = {
            c.claim_id
            for c in bid_round.changes
            if c.action in ("add", "assume") and c.outcome == "applied"
        }
        claims = [
            c.model_copy(update={"text": old.get(c.id, c.text)})
            for c in claims
            if c.id not in added
        ]
    return claims


def tracker_after(run: RunState, vote: int) -> list[TrackerItem]:
    """The tracker after board vote `vote` (1 is the first): items raised by then, fixed only
    if their raising seat resolved them by then, answered only in earlier rounds."""
    items = []
    for item in run.tracker:
        if item.raised_round > vote:
            continue
        resolved = any(h.state == "resolved" and h.round <= vote for h in item.history)
        items.append(
            item.model_copy(
                update={
                    "status": "fixed" if resolved else "open",
                    "answered_in": [r for r in item.answered_in if r < vote],
                    "history": [h for h in item.history if h.round <= vote],
                }
            )
        )
    return items


def replay_responses(data: dict[str, Any]) -> dict[str, Any]:
    """Every stage's answer for the recorded run, as the endpoints would have given it."""
    run = recorded_state(data)
    seats = len(run.rounds[0].seats) if run.rounds else 0
    seat_steps = [s for s in run.steps if s.stage == 3]
    editor_steps = [s for s in run.steps if s.stage == 4]
    last = len(run.revisions)

    def votes_steps(vote: int) -> list:  # noqa: ANN202 - step records
        return seat_steps[(vote - 1) * seats : vote * seats]

    def stop_after(vote: int) -> StopDecision:
        if vote != last + 1 or run.stop is None:
            return GOING_ON
        # Stop lines are code's words: written again from the reasons, in today's wording.
        pairs = zip(run.stop.reasons, run.stop.lines, strict=False)
        lines = [STOP_LINES.get(reason, line) for reason, line in pairs]
        return run.stop.model_copy(update={"lines": lines})

    case_file = run.case_file
    assert case_file is not None and run.board_plan is not None and run.design is not None
    discover = DiscoverResponse(
        run_id=run.run_id,
        mode="sample",
        brief=run.brief,
        country_code="",
        checks=InputChecks(injection="passed", is_brief=True),
        notices=[],
        case_file=case_file,
        flags=run.flags or case_file.flags,
        board_plan=run.board_plan,
        ignored_signals=[],
        steps=[s for s in run.steps if s.stage == 1],
    )
    draft = DraftResponse(
        design=run.design,
        efforts=[],
        estimate=run.estimate,
        schedule=run.schedule,
        claims=claims_after(run, 0),
        draft_no=1,
        retagged=[],
        steps=[s for s in run.steps if s.stage == 2],
    )
    board = BoardResponse(
        round=run.rounds[0],
        tracker=tracker_after(run, 1),
        verdict=final_verdict(run.rounds[0], tracker_after(run, 1)),
        stop=stop_after(1),
        steps=votes_steps(1),
    )
    revisions = []
    for done, bid_round in enumerate(run.revisions, start=1):
        vote = done + 1
        tracker = tracker_after(run, vote)
        revisions.append(
            RevisionResponse(
                bid_round=bid_round,
                round=run.rounds[done],
                claims=claims_after(run, done),
                draft_no=done + 1,
                tracker=tracker,
                verdict=final_verdict(run.rounds[done], tracker),
                stop=stop_after(vote),
                steps=[*editor_steps[done - 1 : done], *votes_steps(vote)],
            ).model_dump(mode="json")
        )
    # The report is code's own output, built again so its words match today's code.
    final = run.model_copy(update={"stop": stop_after(last + 1)})
    report = ReportResponse(report=build_report(final))
    return {
        "recorded": True,
        "discover": discover.model_dump(mode="json"),
        "draft": draft.model_dump(mode="json"),
        "board": board.model_dump(mode="json"),
        "revise": revisions,
        "report": report.model_dump(mode="json"),
    }
