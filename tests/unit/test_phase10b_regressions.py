"""Regressions from the first full Northwind run on the gateway (Phase 10b):
tests/fixtures/northwind-claude-run.json. Model fields in the fixture are tier names only."""

import json
from datetime import date
from pathlib import Path

from domain.cost import estimate_cost, stage_days
from schemas.cost import PhaseEffort
from schemas.state import RunState

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind-claude-run.json"


def run() -> RunState:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return RunState.model_validate({k: v for k, v in data.items() if k != "report"})


def sized(state: RunState) -> list[PhaseEffort]:
    """The Delivery Manager's stages as it sized them (weeks), from the costed days."""
    return [
        PhaseEffort(no=p.no, engineers=p.engineers, weeks=p.days / 5)
        for p in state.estimate.phases  # type: ignore[union-attr]
    ]


# --- 6. Whole stage days that add up, and costed days equal scheduled days ---


def test_northwind_stage_days_are_whole_and_add_up_to_the_planned_days() -> None:
    state = run()
    # The live run costed 10, 7.5 and 2.5 days but scheduled 10, 8 and 3 (21): the CFO noticed.
    assert [p.days for p in state.estimate.phases] == [10.0, 7.5, 2.5]  # type: ignore[union-attr]
    assert [p.working_days for p in state.schedule.phases] == [10, 8, 3]  # type: ignore[union-attr]
    efforts = sized(state)
    assert stage_days(efforts) == [10, 8, 2]


def test_costed_days_equal_scheduled_days_and_go_live_follows() -> None:
    from services.draft import schedule_for

    efforts = sized(run())
    estimate = estimate_cost(efforts, 600, "USD")
    schedule = schedule_for(date(2026, 12, 7), efforts)
    assert schedule is not None
    assert [p.days for p in estimate.phases] == [p.working_days for p in schedule.phases]
    assert estimate.engineer_days == 40 and estimate.total == 24000
    assert schedule.go_live > schedule.phases[-1].end


def test_stage_days_round_half_up_and_keep_every_stage() -> None:
    def days(*weeks: float) -> list[int]:
        return stage_days([PhaseEffort(no=i, engineers=1, weeks=w) for i, w in enumerate(weeks, 1)])

    assert days(2, 1.3) == [10, 7]  # 16.5 days: 17, half rounds up
    assert days(0.1, 0.1) == [1, 1]  # a stage is never under one day
    assert days(4) == [20]


# --- 7. The cost calculator always runs for the Delivery Manager's stages ---


def test_northwind_the_cost_tool_step_is_recorded_when_the_model_skipped_it() -> None:
    from services.draft import with_cost_tool

    state = run()
    dm = next(s for s in state.steps if s.agent == "delivery_manager")
    # The live run: the main tier sized the stages without calling the tool.
    assert dm.tool_calls == []
    efforts = sized(state)
    step = with_cost_tool(dm, efforts, 600, "USD")
    [call] = step.tool_calls
    assert call.tool == "cost_calculator" and call.ok
    assert call.result["total"] == 24000 and [p["days"] for p in call.input["phases"]] == [10, 8, 2]
    assert with_cost_tool(step, efforts, 600, "USD").tool_calls == step.tool_calls  # never twice
    assert with_cost_tool(dm, efforts, None, "USD").tool_calls == []  # no rate, nothing to price
