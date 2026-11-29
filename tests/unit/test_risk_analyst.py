"""The Risk & Compliance Analyst (Phase 5, item 2): code checks its statements, places them, and
never lets a failed call stop the draft. Fake model only."""

import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

import config
from domain.risks import REFUSED_INVENTED, REFUSED_UNBACKED, allowed_rules, check_answer
from schemas.answers import RiskAnalystAnswer
from schemas.common import FROM_MODEL
from schemas.state import RunState

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind-claude-run-2.json"


def run() -> RunState:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def answer(risks: list[dict], compliance: list[dict] | None = None) -> RiskAnalystAnswer:
    return RiskAnalystAnswer.model_validate({"risks": risks, "compliance": compliance or []})


def checked(risks: list[dict], compliance: list[dict] | None = None, country: str = "DE"):  # noqa: ANN201
    state = run()
    return check_answer(answer(risks, compliance), state.case_file, state.brief, country, [])  # type: ignore[arg-type]


# --- Code owns the facts ---


def test_regulation_names_come_from_the_code_list_by_country() -> None:
    assert allowed_rules("DE") == ("GDPR",) and allowed_rules("FR") == ("GDPR",)
    assert allowed_rules("GB") == ("UK GDPR",)
    assert allowed_rules("US") == () and allowed_rules("PK") == ()


def test_an_invented_regulation_is_refused_and_an_allowed_one_kept() -> None:
    notes = [
        {"text": "Confirm which GDPR duties apply to claim status data."},
        {"text": "Confirm the HIPAA rules for claim records."},
    ]
    result = checked([], notes, country="DE")
    assert [n.text for n in result.notes] == [
        "Confirm with the client: Confirm which GDPR duties apply to claim status data."
    ]
    assert result.refused == [REFUSED_INVENTED]
    # In a country with no listed regulation, GDPR is invented too.
    assert checked([], notes[:1], country="US").refused == [REFUSED_INVENTED]
    local = [{"text": "Confirm which local data protection rules apply to claim status data."}]
    assert checked([], local, country="US").notes


def test_a_risk_needs_a_requirement_id_or_a_case_file_fact() -> None:
    state = run()
    rid = state.case_file.requirements[0].id  # type: ignore[union-attr]
    result = checked(
        [
            {
                "text": "Integration may slip, so we will agree the interface first.",
                "covers": [rid],
            },
            {"text": "Staff may leave, so we will keep a bench of engineers.", "covers": []},
            {"text": "Made up id, so we will plan for it.", "covers": ["R99"]},
        ]
    )
    assert [(r.text, r.covers, r.origin, r.section) for r in result.risks] == [
        ("Integration may slip, so we will agree the interface first.", [rid], "analyst", "risks")
    ]
    assert result.refused == [REFUSED_UNBACKED, REFUSED_UNBACKED]


def test_the_answer_is_capped_and_each_statement_is_at_most_twenty_words() -> None:
    risks = [{"text": "Risk on the claims interface, so we will test early.", "covers": []}]
    many = RiskAnalystAnswer.model_validate(
        {"risks": risks * 6, "compliance": [{"text": "Confirm local data protection rules."}] * 3}
    )
    assert (len(many.risks), len(many.compliance)) == (config.RISK_MAX, config.COMPLIANCE_MAX)
    long = {"risks": [{"text": " ".join(["word"] * 21), "covers": []}]}
    with pytest.raises(ValidationError, match="at most 20 words"):
        RiskAnalystAnswer.model_validate(long, context={FROM_MODEL: True})


def test_a_risk_the_proposal_already_states_is_not_added_twice() -> None:
    from domain.risks import REFUSED_REPEAT
    from schemas.claims import Claim

    state = run()
    existing = [
        Claim(id="C1", section="risks", text="Claim calls peak in early January.", origin="brief")
    ]
    result = check_answer(
        answer([{"text": "Claim calls peak in early January.", "covers": []}]),
        state.case_file,  # type: ignore[arg-type]
        state.brief,
        "DE",
        existing,
    )
    assert result.risks == [] and result.refused == [REFUSED_REPEAT]


# --- In the draft: beside the Proposal Writer, and never stopping the run ---


def test_the_analyst_runs_at_the_same_time_as_the_proposal_writer() -> None:
    from pydantic import BaseModel

    from llm.client import ChatReply, ChatRequest, Runtime, run_agent
    from llm.fake import FakeChatModel, FakeClock, reply_json
    from services.draft import analyst_safely

    clock = FakeClock()

    class Slow(FakeChatModel):
        async def complete(self, request: ChatRequest) -> ChatReply:
            self.started_at.append(clock.now)
            await asyncio.sleep(0)  # let the other call start, as a real network call would
            await clock.sleep(5.0)  # every call takes 5 s on the fake clock
            return await super().complete(request)

    model = Slow([reply_json({"value": 1}), reply_json({"risks": [], "compliance": []})])
    model.started_at = []  # type: ignore[attr-defined]
    runtime = Runtime(model=model, sleep=clock.sleep, clock=clock)
    state = run()

    class Value(BaseModel):
        value: int = 0

    async def pair() -> list[object]:
        return await asyncio.gather(
            run_agent("proposal_manager", "s", "u", Value, runtime=runtime),
            analyst_safely(state.case_file, state.design, state.schedule, "DE", runtime),  # type: ignore[arg-type]
        )

    asyncio.run(pair())
    # Both calls started before either finished: they overlap on the clock.
    assert model.started_at == [1000.0, 1000.0]  # type: ignore[attr-defined]
