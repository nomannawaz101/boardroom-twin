"""Business Analyst (Haiku): is this a brief? Writes the case file and the 5 board flags."""

from datetime import date

import config
from agents.common import inputs_block, plural, system_prompt, with_text
from agents.registry import passed_line, received_line
from guards.input import CheckedInput, wrap_brief
from llm.client import AgentResult, Runtime, run_agent
from schemas.case_file import FLAG_NAMES, CaseFile, RequirementsAnswer
from schemas.step import StepRecord

AGENT_ID = "business_analyst"
FLAG_COUNT = len(FLAG_NAMES)


async def run(
    checked: CheckedInput, today: date, runtime: Runtime, thin: list[str] | None = None
) -> AgentResult[CaseFile]:
    """`thin` names what a first answer left out; the retry is told exactly that."""
    payload: dict[str, object] = {
        "today": today.isoformat(),
        "client": checked.client,
        "country": checked.country,
    }
    if thin:
        payload["your_last_answer_was_thin"] = thin
    user = "\n".join([inputs_block(payload), checked.wrapped_brief])
    return await run_agent(AGENT_ID, system_prompt(AGENT_ID), user, CaseFile, runtime=runtime)


REQUIREMENTS_PASS_PROMPT = "requirements_pass"
EXTRA_PASS_LABEL = "Business Analyst (extra requirements pass)"


async def run_requirements_pass(
    checked: CheckedInput, runtime: Runtime, still_missing: list[str]
) -> AgentResult[RequirementsAnswer]:
    """One focused call with a smaller prompt: only requirements and named systems."""
    user = "\n".join([inputs_block({"still_missing": still_missing}), checked.wrapped_brief])
    return await run_agent(
        AGENT_ID,
        system_prompt(REQUIREMENTS_PASS_PROMPT, max_requirements=config.FIRST_PASS_REQUIREMENTS),
        user,
        RequirementsAnswer,
        runtime=runtime,
        default=RequirementsAnswer(),
    )


CHUNK_PASS_LABEL = "Business Analyst (requirements, brief read in parts)"


async def run_requirements_part(
    part: str, number: int, parts: int, runtime: Runtime
) -> AgentResult[RequirementsAnswer]:
    """One part of a long brief, read for its requirements only, on the fast tier."""
    user = "\n".join([inputs_block({"part": f"{number} of {parts}"}), wrap_brief(part)])
    return await run_agent(
        AGENT_ID,
        system_prompt(REQUIREMENTS_PASS_PROMPT, max_requirements=config.CHUNK_REQUIREMENTS),
        user,
        RequirementsAnswer,
        runtime=runtime,
        default=RequirementsAnswer(),
        tier=config.FAST_TIER,
    )


def describe_parts_pass(step: StepRecord, parts: int, requirements: int) -> StepRecord:
    """The parts of a long brief, read for requirements, as one step record."""
    flags = [*step.flags, "extra_requirements_pass"]
    marked = step.model_copy(update={"label": CHUNK_PASS_LABEL, "flags": flags})
    summary = (
        f"Read the long brief again in {plural(parts, 'part')} and listed "
        f"{plural(requirements, 'requirement')}, each with an exact quote."
    )
    return with_text(
        marked,
        summary,
        received_line(AGENT_ID, "the brief again, in parts, because it is long."),
        passed_line(AGENT_ID, "the requirements found in each part, added to the case file."),
    )


def describe_extra_pass(step: StepRecord, requirements: int, systems: int) -> StepRecord:
    """The extra pass is its own step record, marked as such."""
    flags = [*step.flags, "extra_requirements_pass"]
    marked = step.model_copy(update={"label": EXTRA_PASS_LABEL, "flags": flags})
    summary = (
        f"Extra requirements pass: listed {plural(requirements, 'requirement')} and "
        f"{plural(systems, 'named system')} from the brief, each with an exact quote."
    )
    return with_text(
        marked,
        summary,
        received_line(AGENT_ID, "the brief again, because the first answer was thin."),
        passed_line(AGENT_ID, "the extra requirements, added to the case file."),
    )


def describe(step: StepRecord, case_file: CaseFile, dropped: int, brief_chars: int) -> StepRecord:
    summary = (
        f"Read the brief once. Wrote a case file with {plural(len(case_file.goals), 'goal')} "
        f"and {plural(len(case_file.warnings), 'warning sign')}, each backed by an exact quote, "
        f"listed {plural(len(case_file.requirements), 'requirement')} from the brief, "
        f"and set {FLAG_COUNT} context flags."
    )
    if dropped:
        summary += f" Code dropped {plural(dropped, 'signal')} whose quote is not in the brief."
    if "seniority" in case_file.flags.assumed:
        summary += " The deal size was unclear, so code assumed a large deal."
    return with_text(
        step,
        summary,
        received_line(AGENT_ID, f"the brief ({brief_chars:,} characters), checked by code first."),
        passed_line(AGENT_ID, f"the case file. The {FLAG_COUNT} flags choose the board."),
    )
