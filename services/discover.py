"""Stage 1: input guards G1 to G8, the Business Analyst, then the board composer."""

import uuid
from datetime import date

from agents import business_analyst
from config import RunMode
from domain.board_composer import compose_board
from domain.errors import NotABrief, StepFailed
from domain.requirements import checked_peak, numbered, with_peak
from guards.input import check_discover_request
from guards.output import contains_quote, split_signals
from llm.client import Runtime
from schemas.requests import DiscoverRequest
from schemas.responses import DiscoverResponse, InputChecks
from services.logs import log_step


async def discover(
    request: DiscoverRequest, runtime: Runtime, mode: RunMode, today: date
) -> DiscoverResponse:
    checked = check_discover_request(request)  # raises before any AI call
    run_id = uuid.uuid4().hex
    result = await business_analyst.run(checked, today, runtime)
    log_step(run_id, result.step)
    case_file = result.answer
    if case_file is None:
        raise StepFailed()
    if not case_file.is_brief:
        raise NotABrief()
    kept, dropped = split_signals(case_file.warnings, checked.brief)
    quoted = [r for r in case_file.requirements if contains_quote(r.quote, checked.brief)]
    systems = [s for s in case_file.systems if contains_quote(s.quote, checked.brief)]
    unquoted = len(case_file.requirements) - len(quoted) + len(case_file.systems) - len(systems)
    peak, peak_quote = checked_peak(
        case_file.peak,
        case_file.peak_quote,
        contains_quote(case_file.peak_quote, checked.brief),
    )
    requirements = numbered(with_peak(quoted, peak, peak_quote))
    case_file = case_file.model_copy(
        update={
            "client": checked.client,
            "country": checked.country,
            "warnings": kept,
            "requirements": requirements,
            "peak": peak,
            "peak_quote": peak_quote,
            "systems": systems,
        }
    )
    step = business_analyst.describe(
        result.step, case_file, len(dropped) + unquoted, len(checked.brief)
    )
    return DiscoverResponse(
        run_id=run_id,
        mode=mode,
        brief=checked.brief,
        country_code=checked.country_code,
        checks=InputChecks(injection="notice" if checked.notices else "passed", is_brief=True),
        notices=checked.notices,
        case_file=case_file,
        flags=case_file.flags,
        board_plan=compose_board(case_file.flags),
        ignored_signals=dropped,
        steps=[step],
    )
