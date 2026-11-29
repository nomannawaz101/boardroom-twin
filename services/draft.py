"""Stage 2: Solution Architect, then Delivery Manager, then Proposal Manager; code checks all.

The Risk & Compliance Analyst joins in Phase 5, running beside the Delivery Manager.
"""

import asyncio
import json
import math
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel

import config
from agents import (
    bid_manager,
    delivery_manager,
    proposal_manager,
    risk_analyst,
    solution_architect,
)
from domain.brief_check import brief_check
from domain.brief_facts import holiday_library_code
from domain.claims import (
    assemble_claims,
    clean_statements,
    grounded_assumption,
    honest_commercial_model,
    next_claim_id,
    no_unstated_basis,
)
from domain.cost import choose_efforts, choose_rate, estimate_cost, stage_days
from domain.design import checked_design, without_unsupported_read_only
from domain.duration import duration_statement, from_case_file, plan_differs, planned_working_days
from domain.errors import StepFailed, cause_of
from domain.requirements import assumed_constraints, committed_constraints, requirement_gaps
from domain.risks import CheckedRisks, allowed_rules, check_answer
from domain.timeline import choose_start, plan_schedule
from guards.input import recheck_brief
from guards.output import (
    brief_facts_as_notes,
    known_numbers,
    number_guard,
    numbers_in,
    quote_guard,
)
from llm.client import AgentResult, Runtime
from schemas.answers import RiskAnalystAnswer, SolutionArchitectAnswer
from schemas.case_file import CaseFile, stated_contract_type
from schemas.claims import ASSUMPTION_PREFIX, Claim, DraftClaim
from schemas.cost import CostEstimate, PhaseEffort
from schemas.responses import DraftResponse
from schemas.state import RunState
from schemas.step import StepRecord, ToolCallRecord
from schemas.timeline import Schedule
from services.logs import log_step
from tools import cost_calculator, currency_rate, public_holidays
from tools.cost_calculator import RATE_NOT_STATED
from tools.currency_rate import RateLookup, reference_rate
from tools.public_holidays import HolidayLookup, national_holidays
from tools.registry import ToolContext, run_tool

DRAFT_NO = 1
STALE_STATE = "This run is missing its case file. Please start again from the brief."


def require[T: BaseModel](result: AgentResult[T], run_id: str) -> T:
    """An agent that failed after every retry fails the stage, so the page offers a Retry card."""
    log_step(run_id, result.step)
    if result.answer is None:
        raise StepFailed(cause=cause_of(result.step.error))
    return result.answer


def checked_claims(
    claims: list[Claim],
    brief: str,
    tool_results: list[dict[str, Any]],
    efforts: list[PhaseEffort],
) -> tuple[list[Claim], list[str]]:
    """G10 then G9: quotes must be in the brief; numbers must come from the brief or code."""
    quoted = quote_guard(claims, brief)
    extra = [x for e in efforts for x in (e.no, e.engineers, e.weeks)]
    numbered = number_guard(quoted.claims, known_numbers(brief, tool_results, extra))
    flagged = set(quoted.flagged_ids) | set(numbered.flagged_ids)
    return numbered.claims, [c.id for c in numbered.claims if c.id in flagged]


async def holiday_lookup(
    country: str, start: date | None, efforts: list[PhaseEffort]
) -> HolidayLookup | None:
    """Code asks the public holidays tool for the country's national holidays, over a window
    long enough for the planned working days, before any date is worked out."""
    if start is None or not efforts:
        return None
    working_days = sum(stage_days(efforts))
    span = math.ceil(working_days * config.HOLIDAY_WINDOW_FACTOR) + config.HOLIDAY_WINDOW_SLACK_DAYS
    code = config.COUNTRIES.get(country, "")
    if code:
        return await national_holidays(code, start, start + timedelta(days=span))
    # A country the brief names that is not on the form's list: the holidays library only.
    other = holiday_library_code(country)
    return await national_holidays(other, start, start + timedelta(days=span), library_only=True)


async def rate_lookup(
    country: str, estimate: CostEstimate | None, today: date
) -> RateLookup | None:
    """A reference rate only when the client's country uses another currency than the cost."""
    local = config.COUNTRY_CURRENCIES.get(config.COUNTRIES.get(country, ""), "")
    if estimate is None or not local or local == estimate.currency:
        return None
    return await reference_rate(estimate.total, estimate.currency, local, today)


def with_rate_tool(step: StepRecord, lookup: RateLookup | None) -> StepRecord:
    """The rate lookup on the Delivery Manager's step; a miss is recorded as well."""
    if lookup is None or (lookup.reference is None and not config.public_tools_on()):
        return step
    record = ToolCallRecord(
        tool=currency_rate.NAME,
        input=lookup.tool_input(),
        result=lookup.tool_result(),
        ok=lookup.reference is not None,
        ms=lookup.ms,
    )
    return step.model_copy(update={"tool_calls": [*step.tool_calls, record]})


def with_holiday_tool(step: StepRecord, lookup: HolidayLookup | None) -> StepRecord:
    """The holiday lookup, shown on the Delivery Manager's step like any tool call."""
    if lookup is None:
        return step
    record = ToolCallRecord(
        tool=public_holidays.NAME,
        input=lookup.tool_input(),
        result=lookup.tool_result(),
        ok=lookup.checked,
        ms=lookup.ms,
    )
    return step.model_copy(update={"tool_calls": [*step.tool_calls, record]})


def schedule_for(
    start: date | None,
    efforts: list[PhaseEffort],
    lookup: HolidayLookup | None = None,
    country: str = "",
) -> Schedule | None:
    if start is None or not efforts:
        return None
    # The same whole days the cost uses: costed days and scheduled days never differ.
    days = stage_days(efforts)
    stages = [(e.no, d) for e, d in zip(efforts, days, strict=True)]
    if lookup is None or not lookup.checked:
        return plan_schedule(start, stages)
    schedule = plan_schedule(start, stages, lookup.dates, checked=True)
    return schedule.model_copy(
        update={"holidays_country": country, "holidays_source": lookup.source}
    )


def is_assumption_draft(claim: DraftClaim) -> bool:
    """A drafted line that will show TO CONFIRM (see domain.claims.tagged)."""
    asks = claim.text.strip().lower().startswith(ASSUMPTION_PREFIX.strip().lower())
    return claim.origin == "assumption" or claim.section == "assumptions" or asks


def without_refused_costs(step: StepRecord) -> StepRecord:
    """A cost the model tried with a rate the brief does not state is not shown anywhere: no
    number worked out from that rate reaches the activity rail or the statements' checks."""
    kept = [
        call
        for call in step.tool_calls
        if not (call.tool == cost_calculator.NAME and call.result.get("error") == RATE_NOT_STATED)
    ]
    if len(kept) == len(step.tool_calls):
        return step
    return step.model_copy(update={"tool_calls": kept})


def with_cost_tool(
    step: StepRecord, efforts: list[PhaseEffort], rate: float | None, currency: str
) -> StepRecord:
    """The cost calculator always runs for the Delivery Manager's stages. The main tier cannot
    be made to call a tool (the gateway refuses a forced tool choice there), so when the model
    did not call it, code runs it on the same whole stage days the estimate uses and records it
    on the step. Code's estimate stays the final word either way."""
    called = any(call.tool == cost_calculator.NAME for call in step.tool_calls)
    if called or not efforts or not rate:
        return step
    days = stage_days(efforts)
    arguments = {
        "phases": [
            {"no": e.no, "people": e.engineers, "days": d}
            for e, d in zip(efforts, days, strict=True)
        ],
        "rate": rate,
        "currency": currency,
    }
    outcome = run_tool(cost_calculator.NAME, json.dumps(arguments), ToolContext())
    record = ToolCallRecord(
        tool=outcome.name, input=outcome.input, result=outcome.result, ok=outcome.ok, ms=outcome.ms
    )
    return step.model_copy(update={"tool_calls": [*step.tool_calls, record]})


def with_duration_check(
    claims: list[Claim],
    case_file: CaseFile,
    schedule: Schedule | None,
    estimate: CostEstimate | None,
) -> list[Claim]:
    """When the plan is more than 25 percent off the duration the brief states, the timeline
    says so in the brief's own words (FROM BRIEF), and the report asks for a decision."""
    stated = from_case_file(case_file)
    planned = planned_working_days(schedule, estimate, claims)
    if not plan_differs(planned, stated) or stated is None:
        return claims
    statement = Claim(
        id=next_claim_id(claims),
        section="timeline",
        text=duration_statement(stated, planned),
        origin="brief",
        quote=stated.quote,
        locked=True,
    )
    return [*claims, statement]


async def analyst_safely(
    case_file: CaseFile,
    design: SolutionArchitectAnswer,
    schedule: Schedule | None,
    country_code: str,
    runtime: Runtime,
) -> AgentResult[RiskAnalystAnswer]:
    """The Risk & Compliance Analyst never stops the draft: if its call cannot answer, the run
    goes on without its statements and its step says why."""
    started = runtime.elapsed_ms()
    try:
        return await risk_analyst.run(
            case_file, design, schedule, allowed_rules(country_code), runtime
        )
    except StepFailed as error:
        step = risk_analyst.failed_step(runtime, started, f"{error.cause or 'server'}: stopped")
        return AgentResult(answer=None, step=step)


def drafted_claims(drafts: list[DraftClaim]) -> list[Claim]:
    """The Proposal Writer's statements as claims, to check the analyst's against."""
    return [
        Claim(id=f"D{n}", section=d.section, text=d.text, origin=d.origin)
        for n, d in enumerate(drafts, start=1)
    ]


def code_results(estimate: CostEstimate | None, schedule: Schedule | None) -> list[dict[str, Any]]:
    return [m.model_dump(mode="json") for m in (estimate, schedule) if m is not None]


async def draft(state: RunState, runtime: Runtime, today: date) -> DraftResponse:
    runtime.join_run(state.run_id, state.steps)
    case_file = state.case_file
    if case_file is None or not case_file.is_brief:
        raise StepFailed(STALE_STATE)
    brief = recheck_brief(state.brief)
    brief_numbers = numbers_in(brief)

    sa = await solution_architect.run(case_file, runtime)
    design = checked_design(require(sa, state.run_id), case_file.systems, brief)

    # The cost calculator may use only a day rate the brief states.
    runtime.tool_context = ToolContext(brief=brief, brief_numbers=frozenset(brief_numbers))
    dm = await delivery_manager.run(case_file, design, runtime)
    sizing = require(dm, state.run_id)
    efforts = choose_efforts(sizing, case_file.team)
    rate, currency = choose_rate(sizing.day_rate, case_file.rate, brief_numbers)
    estimate = estimate_cost(efforts, rate, currency) if efforts and rate else None
    dm_step = with_cost_tool(without_refused_costs(dm.step), efforts, rate, currency)
    start = choose_start([case_file.start, sizing.start], brief_numbers, today)
    # The two public tools run at the same time: holidays for the dates, a reference rate
    # for the cost.
    lookup, rate = await asyncio.gather(
        holiday_lookup(case_file.country, start, efforts),
        rate_lookup(case_file.country, estimate, today),
    )
    if rate is not None and rate.reference is not None and estimate is not None:
        estimate = estimate.model_copy(update={"reference": rate.reference})
    schedule = schedule_for(start, efforts, lookup, case_file.country)
    dm_step = with_rate_tool(with_holiday_tool(dm_step, lookup), rate)

    country_code = config.COUNTRIES.get(case_file.country, "")
    pm, analyst = await asyncio.gather(
        proposal_manager.run(case_file, design, estimate, schedule, efforts, runtime),
        analyst_safely(case_file, design, schedule, country_code, runtime),
    )
    written = require(pm, state.run_id)
    pm_step = pm.step
    missing = requirement_gaps(case_file.requirements, written.claims)
    assumed = assumed_constraints(case_file.requirements, written.claims)
    # One retry naming the requirements no statement covers and the stated constraints only an
    # assumption covers. It is kept only if it is no worse on either; what stays is shown.
    if missing or assumed:
        retry = await proposal_manager.run(
            case_file,
            design,
            estimate,
            schedule,
            efforts,
            runtime,
            uncovered=missing,
            assumed=assumed,
        )
        log_step(state.run_id, retry.step)
        if retry.answer is not None and retry.answer.claims:
            gaps = requirement_gaps(case_file.requirements, retry.answer.claims)
            still = assumed_constraints(case_file.requirements, retry.answer.claims)
            if len(gaps) <= len(missing) and len(still) <= len(assumed):
                written = retry.answer
        pm_step = bid_manager.merge_steps(pm_step, retry.step)
    tool_results = [call.result for call in dm_step.tool_calls] + code_results(estimate, schedule)
    contract = stated_contract_type(case_file.flags.contract_type if case_file.flags else None)
    # A drafted TO CONFIRM line that names something the brief and case file do not is
    # dropped, like an editor's invented assumption.
    source = f"{brief} {case_file.model_dump_json()}"
    drafted = [
        c
        for c in written.claims
        if not (is_assumption_draft(c) and not grounded_assumption(c.text, source))
    ]
    # The analyst's statements, checked by code against the drafted proposal.
    checked_risks = (
        check_answer(analyst.answer, case_file, brief, country_code, drafted_claims(drafted))
        if analyst.answer is not None
        else CheckedRisks()
    )
    drafted = [*drafted, *checked_risks.risks, *checked_risks.notes]
    assembled = assemble_claims(drafted, estimate, schedule, efforts)
    honest = without_unsupported_read_only(
        no_unstated_basis(honest_commercial_model(assembled, contract, brief), contract), brief
    )
    claims, retagged = checked_claims(honest, brief, tool_results, efforts)
    # A stated fact is a note, not TO CONFIRM; a promise on a stated constraint is ours.
    claims = brief_facts_as_notes(claims, brief, case_file.requirements)
    claims = committed_constraints(claims, case_file.requirements)
    claims = clean_statements(claims)  # one "Confirm with the client:" prefix, no tag words
    claims = with_duration_check(claims, case_file, schedule, estimate)
    checked = brief_check(claims, case_file, brief, schedule, estimate)  # fixed rules
    claims = checked.claims

    return DraftResponse(
        design=design,
        efforts=efforts,
        estimate=estimate,
        schedule=schedule,
        claims=claims,
        draft_no=DRAFT_NO,
        retagged=retagged,
        brief_checks=checked.checks,
        brief_changes=checked.removed,
        steps=[
            solution_architect.describe(sa.step, design),
            delivery_manager.describe(dm_step, efforts, estimate),
            proposal_manager.describe(pm_step, claims, len(retagged)),
            risk_analyst.describe(
                analyst.step,
                len(checked_risks.risks),
                len(checked_risks.notes),
                checked_risks.refused,
                analyst.answer is not None,
            ),
        ],
    )
