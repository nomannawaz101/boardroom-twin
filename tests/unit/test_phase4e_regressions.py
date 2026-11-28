"""Regressions from the phase-4d preview runs (Phase 4e): brightwater-run-4.json and
northwind-run-2.json. Each test feeds what the fixture recorded through today's code."""

import asyncio
import json
from pathlib import Path

from llm.client import Runtime, run_agent
from llm.fake import FakeChatModel, FakeClock, reply_json
from schemas.answers import ScoringSeatAnswer
from schemas.state import RunState

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def state(name: str) -> RunState:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def report_of(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))["report"]


# --- 5. Re-vote answers failed their first check: "previous" entries without "state" ---


def test_the_fixtures_show_every_revote_needing_a_retry_and_round_one_none() -> None:
    for name in ("northwind-run-2.json", "brightwater-run-4.json"):
        seats = [s for s in state(name).steps if s.stage in (3, 4) and s.agent != "bid_manager"]
        first = [s for s in seats if s.start_ms == min(x.start_ms for x in seats)]
        assert all(s.validation_retries == 0 for s in first)


def test_a_failed_check_is_recorded_on_the_step_without_the_reply_text() -> None:
    clock = FakeClock()
    missing_state = {"ratings": [], "quote": "Secret words.", "previous": [{"id": "O1"}]}
    model = FakeChatModel([reply_json(missing_state), reply_json({"previous": []})])
    runtime = Runtime(model=model, sleep=clock.sleep, clock=clock)
    step = asyncio.run(run_agent("cfo", "s", "u", ScoringSeatAnswer, runtime=runtime)).step
    assert step.validation_retries == 1
    assert step.validation_errors == ["previous.0.state: Field required"]
    assert "Secret words" not in json.dumps(step.model_dump())


def test_the_revote_rule_shows_the_entry_shape() -> None:
    from agents.board_seat import REVOTE_RULE
    from agents.common import read_prompt

    assert '{"id": "O1", "state": "partly"}' in REVOTE_RULE and 'not "status"' in REVOTE_RULE
    for prompt in ("scoring_seat", "gate_seat"):
        assert '"previous": [{"id": "O1", "state": "open"}]' in read_prompt(prompt)
