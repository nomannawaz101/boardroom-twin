"""Risk & Compliance Analyst (fast tier, one call): delivery risks and compliance notes.

It runs at the same time as the Proposal Writer, right after the Delivery Manager. Code checks
every statement (domain/risks.py) and places the accepted ones; a failed call never stops the
run.
"""

import config
from agents.common import dump, inputs_block, plural, system_prompt, with_text
from agents.registry import get_agent, passed_line, received_line
from domain.errors import cause_of, plain_message
from llm.client import AgentResult, Runtime, model_badge, run_agent
from schemas.answers import RiskAnalystAnswer, SolutionArchitectAnswer
from schemas.case_file import CaseFile
from schemas.step import StepRecord
from schemas.timeline import Schedule

AGENT_ID = "risk_analyst"


async def run(
    case_file: CaseFile,
    design: SolutionArchitectAnswer,
    schedule: Schedule | None,
    allowed_rules: tuple[str, ...],
    runtime: Runtime,
) -> AgentResult[RiskAnalystAnswer]:
    payload: dict[str, object] = {
        "case_file": dump(case_file),
        "design": dump(design),
        "schedule": dump(schedule),
        "allowed_rule_names": list(allowed_rules),
    }
    system = system_prompt(
        AGENT_ID,
        max_risks=config.RISK_MAX,
        max_notes=config.COMPLIANCE_MAX,
        max_words=config.CLAIM_MAX_WORDS,
    )
    return await run_agent(
        AGENT_ID,
        system,
        inputs_block(payload),
        RiskAnalystAnswer,
        runtime=runtime,
        default=RiskAnalystAnswer(),
    )


def failed_step(runtime: Runtime, started_ms: int, error: str) -> StepRecord:
    """The step when the analyst stopped with an error the run itself survives."""
    spec = get_agent(AGENT_ID)
    model = config.model_for_tier(spec.tier)
    return StepRecord(
        agent=AGENT_ID,
        label=spec.label,
        tier=spec.tier,
        model=model,
        badge=model_badge(model),
        stage=spec.stage,
        start_ms=started_ms,
        duration_ms=runtime.elapsed_ms() - started_ms,
        status="failed",
        error=error,
    )


def describe(
    step: StepRecord, risks: int, notes: int, refused: list[str], answered: bool
) -> StepRecord:
    """Written by code: what the analyst found, what code kept, and why it refused the rest."""
    if not answered:
        reason = plain_message(cause_of(step.error))
        summary = f"Did not finish: {reason} The proposal goes ahead without its risks."
        status = "failed" if step.status == "ok" else step.status
        step = step.model_copy(update={"status": status})
    else:
        summary = (
            f"Named {plural(risks, 'risk')} and {plural(notes, 'compliance note')} that code "
            "kept: the risks go to Risks and mitigations, the notes to Assumptions as TO CONFIRM."
        )
        if refused:
            summary += f" Code refused {plural(len(refused), 'statement')}: {', '.join(refused)}."
    return with_text(
        step,
        summary,
        received_line(AGENT_ID, "the case file, the design and the schedule."),
        passed_line(AGENT_ID, "the checked risks and compliance notes, in the proposal."),
    )
