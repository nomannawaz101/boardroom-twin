"""Stage 1: input guards G1 to G8, the Business Analyst, then the board composer."""

import asyncio
import uuid
from datetime import date

import config
from agents import bid_manager, business_analyst
from config import RunMode
from domain.board_composer import compose_board
from domain.brief_facts import detect_country, resolve_client, resolve_country
from domain.duration import stated_duration
from domain.errors import NotABrief, StepFailed, cause_of
from domain.requirements import (
    brief_chunks,
    checked_peak,
    contract_type_from_brief,
    distinct,
    merged_case_file,
    must_first,
    numbered,
    requirement_candidates,
    thin_problems,
    with_peak,
)
from guards.input import CheckedInput, check_discover_request
from guards.output import contains_quote, split_signals
from llm.client import Runtime
from schemas.case_file import BoardFlags, CaseFile, Requirement, RequirementsAnswer
from schemas.requests import DiscoverRequest
from schemas.responses import DiscoverResponse, InputChecks
from schemas.step import StepRecord
from services.logs import log_step


def quoted_requirements(case_file: CaseFile, brief: str) -> list[Requirement]:
    return [r for r in case_file.requirements if contains_quote(r.quote, brief)]


def with_assumed_seniority(flags: BoardFlags) -> BoardFlags:
    """An unclear deal size becomes config.DEFAULT_SENIORITY, recorded as assumed by code. Only
    code writes `assumed`: whatever the answer put there is replaced."""
    if flags.seniority is not None:
        return flags.model_copy(update={"assumed": []})
    return flags.model_copy(
        update={"seniority": config.DEFAULT_SENIORITY, "assumed": ["seniority"]}
    )


async def requirements_in_parts(
    case_file: CaseFile, checked: CheckedInput, runtime: Runtime, run_id: str
) -> tuple[CaseFile, StepRecord]:
    """A long brief, split by code at headings or blank lines, read again part by part on the
    fast tier. Every answer's requirements and systems join the case file (quotes are checked
    against the whole brief later, as for any answer)."""
    parts = brief_chunks(checked.brief)
    answers = await asyncio.gather(
        *(
            business_analyst.run_requirements_part(part, n, len(parts), runtime)
            for n, part in enumerate(parts, start=1)
        )
    )
    found: list[Requirement] = []
    systems = list(case_file.systems)
    step = answers[0].step
    for i, answer in enumerate(answers):
        log_step(run_id, answer.step)
        if i:
            step = bid_manager.merge_steps(step, answer.step)
        if answer.answer is not None:
            found.extend(answer.answer.requirements)
            systems.extend(answer.answer.systems)
    merged = case_file.model_copy(
        update={"requirements": [*case_file.requirements, *found], "systems": systems}
    )
    listed = len([r for r in found if contains_quote(r.quote, checked.brief)])
    return merged, business_analyst.describe_parts_pass(step, len(parts), listed)


def named_country(brief: str, answered: str) -> str:
    """The country the brief names: code's own reading first, then the analyst's answer when
    the brief contains it. "" when the brief names none."""
    found = detect_country(brief)
    if found:
        return found
    return resolve_country("", answered, brief).value


def duration_fields(brief: str, start: date | None) -> dict[str, object]:
    """The case file's stated duration, found by code; none when the brief states none."""
    found = stated_duration(brief, start)
    if found is None:
        return {}
    return {
        "duration_quote": found.quote,
        "duration_min_days": found.min_days,
        "duration_max_days": found.max_days,
    }


async def discover(
    request: DiscoverRequest, runtime: Runtime, mode: RunMode, today: date
) -> DiscoverResponse:
    checked = check_discover_request(request)  # raises before any AI call
    run_id = uuid.uuid4().hex
    runtime.join_run(run_id, [])
    result = await business_analyst.run(checked, today, runtime)
    log_step(run_id, result.step)
    case_file = result.answer
    if case_file is None:
        raise StepFailed(cause=cause_of(result.step.error))
    if not case_file.is_brief:
        raise NotABrief()
    step = result.step
    problems = thin_problems(
        quoted_requirements(case_file, checked.brief), case_file.flags, checked.brief
    )
    if problems:  # one retry, told exactly what was thin; the two answers are merged by code
        retry = await business_analyst.run(checked, today, runtime, thin=problems)
        log_step(run_id, retry.step)
        if retry.answer is not None and retry.answer.is_brief:
            case_file = merged_case_file(case_file, retry.answer)
        step = bid_manager.merge_steps(step, retry.step)
    extra_steps = []
    # Requirements only: the extra pass cannot fix flags, so a known flag stands in for them.
    still = thin_problems(
        quoted_requirements(case_file, checked.brief), BoardFlags(personal_data=True), checked.brief
    )
    long_brief = len(checked.brief) > config.LONG_BRIEF_CHARS
    if long_brief:  # read again in parts, each for its own requirements
        case_file, parts_step = await requirements_in_parts(case_file, checked, runtime, run_id)
        extra_steps.append(parts_step)
    elif problems and still:  # still thin on requirements: one focused extra pass
        extra = await business_analyst.run_requirements_pass(checked, runtime, still)
        log_step(run_id, extra.step)
        found = extra.answer or RequirementsAnswer()
        more = CaseFile(is_brief=True, requirements=found.requirements, systems=found.systems)
        case_file = merged_case_file(case_file, more)
        extra_steps.append(
            business_analyst.describe_extra_pass(
                extra.step,
                len(quoted_requirements(more, checked.brief)),
                len([s for s in found.systems if contains_quote(s.quote, checked.brief)]),
            )
        )
    case_file = case_file.model_copy(update={"flags": with_assumed_seniority(case_file.flags)})
    if case_file.flags.contract_type is None:  # the brief's billing phrase, when it has one
        flags = case_file.flags.model_copy(
            update={"contract_type": contract_type_from_brief(checked.brief)}
        )
        case_file = case_file.model_copy(update={"flags": flags})
    kept, dropped = split_signals(case_file.warnings, checked.brief)
    quoted = quoted_requirements(case_file, checked.brief)
    systems = [s for s in case_file.systems if contains_quote(s.quote, checked.brief)]
    unquoted = len(case_file.requirements) - len(quoted) + len(case_file.systems) - len(systems)
    peak, peak_quote = checked_peak(
        case_file.peak,
        case_file.peak_quote,
        contains_quote(case_file.peak_quote, checked.brief),
    )
    # Each requirement once (the main answer and the extra passes can list the same one),
    # must-style first, within the cap, then numbered R1, R2, ...
    kept_requirements = must_first(distinct(quoted)[0])[: config.MAX_REQUIREMENTS]
    requirements = numbered(with_peak(kept_requirements, peak, peak_quote))
    # The client and the country: the form's, when given and not a sample's leftover, else the
    # brief's; never a default (domain/brief_facts.py).
    client = resolve_client(checked.client, case_file.client, checked.brief)
    country = resolve_country(checked.country, case_file.country, checked.brief)
    notes = [n for n in (client.note, country.note) if n]
    codes = [name for name, fact in (("client", client), ("country", country)) if fact.note]
    flags = case_file.flags.model_copy(update={"assumed": [*case_file.flags.assumed, *codes]})
    case_file = case_file.model_copy(
        update={
            "client": client.value,
            "country": country.value,
            "client_source": client.source,
            "country_source": country.source,
            "brief_country": named_country(checked.brief, case_file.country),
            "flags": flags,
            "fact_notes": notes,
            "requirement_candidates": requirement_candidates(checked.brief),
            **duration_fields(checked.brief, case_file.start or today),
            "warnings": kept,
            "requirements": requirements,
            "peak": peak,
            "peak_quote": peak_quote,
            "systems": systems,
        }
    )
    step = business_analyst.describe(step, case_file, len(dropped) + unquoted, len(checked.brief))
    return DiscoverResponse(
        run_id=run_id,
        mode=mode,
        brief=checked.brief,
        country_code=country.code,
        checks=InputChecks(injection="notice" if checked.notices else "passed", is_brief=True),
        notices=checked.notices,
        case_file=case_file,
        flags=case_file.flags,
        board_plan=compose_board(case_file.flags),
        ignored_signals=dropped,
        steps=[step, *extra_steps],
    )
