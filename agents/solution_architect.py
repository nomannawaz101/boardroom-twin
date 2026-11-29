"""Solution Architect (Sonnet): parts, integrations and phases. No cost and no dates."""

from agents.common import dump, inputs_block, plural, system_prompt, with_text
from agents.registry import passed_line, received_line
from config import MANY_REQUIREMENTS, SA_PARTS, SA_PARTS_MANY, SA_PHASES
from llm.client import AgentResult, Runtime, run_agent
from schemas.answers import MAX_PARTS, SolutionArchitectAnswer
from schemas.case_file import CaseFile
from schemas.step import StepRecord

AGENT_ID = "solution_architect"


def max_parts(requirements: int) -> int:
    """Up to SA_PARTS_MANY parts for a brief with many requirements, else the usual maximum."""
    return SA_PARTS_MANY if requirements >= MANY_REQUIREMENTS else SA_PARTS[1]


async def run(case_file: CaseFile, runtime: Runtime) -> AgentResult[SolutionArchitectAnswer]:
    user = inputs_block({"case_file": dump(case_file)})
    most = max_parts(len(case_file.requirements))
    system = system_prompt(
        AGENT_ID,
        min_parts=SA_PARTS[0],
        max_parts=most,
        min_phases=SA_PHASES[0],
        max_phases=SA_PHASES[1],
    )
    return await run_agent(
        AGENT_ID,
        system,
        user,
        SolutionArchitectAnswer,
        runtime=runtime,
        default=SolutionArchitectAnswer(),
        check={MAX_PARTS: most},
    )


def describe(step: StepRecord, design: SolutionArchitectAnswer) -> StepRecord:
    parts = plural(len(design.parts), "part")
    summary = (
        f"Designed the solution in {parts}, with {plural(len(design.integrations), 'integration')} "
        f"and {plural(len(design.phases), 'delivery stage')}."
    )
    return with_text(
        step,
        summary,
        received_line(AGENT_ID, "the case file, not the full brief."),
        passed_line(AGENT_ID, f"the {len(design.parts)}-part design."),
    )
