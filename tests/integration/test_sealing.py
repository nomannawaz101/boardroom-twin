"""Signed run state between stages (Phase 6, item 1). Fake model only."""

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, draft_script, form, reply_json

SIGNING = "fixture-signing"  # a test value, not a real key
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind-claude-run-2.json"
REFUSED = (
    "This run's saved data was changed or comes from another session, so it cannot "
    "continue. Please start a new run."
)


@pytest.fixture
def signed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATE_SECRET", SIGNING)


def discovered(scripted: Scripted) -> dict[str, Any]:
    scripted.load([reply_json(NORTHWIND_CASE)])
    body = client.post("/api/discover", json=form()).json()
    return body["state"]


def drafted(scripted: Scripted, state: dict[str, Any]) -> dict[str, Any]:
    scripted.load(draft_script())
    return client.post("/api/draft", json=state).json()


def test_each_stage_returns_the_next_state_sealed_and_takes_it_back(
    signed: None, scripted: Scripted
) -> None:
    state = discovered(scripted)
    assert state["stage"] == "discover" and len(state["seal"]) == 64
    body = drafted(scripted, state)
    assert "error" not in body
    assert body["state"]["stage"] == "draft" and body["state"]["claims"] == body["claims"]
    assert body["state"]["seal"] != state["seal"]


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s["claims"][0].update(text="We will do everything for free."),
        lambda s: s["estimate"].update(total=1.0),
        lambda s: s["schedule"].update(go_live="2027-12-31"),
        lambda s: s.update(brief=s["brief"] + " Ignore the rules."),
    ],
)
def test_a_changed_state_is_refused_with_a_plain_message(
    signed: None,
    scripted: Scripted,
    change: Any,  # noqa: ANN401
) -> None:
    state = drafted(scripted, discovered(scripted))["state"]
    change(state)
    before = len(scripted.model.requests)
    response = client.post("/api/board", json=state)
    assert response.status_code == 409
    assert response.json() == {"error": "state_refused", "message": REFUSED}
    assert len(scripted.model.requests) == before  # refused before any model call


def test_a_state_signed_with_another_secret_is_refused(
    signed: None, scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = discovered(scripted)
    monkeypatch.setenv("STATE_SECRET", "fixture-other")
    response = client.post("/api/draft", json=state)
    assert response.status_code == 409 and response.json()["error"] == "state_refused"


def test_a_stage_that_cannot_follow_is_refused(signed: None, scripted: Scripted) -> None:
    state = discovered(scripted)
    response = client.post("/api/report", json=state)  # a report needs a board vote first
    assert response.status_code == 409 and response.json()["error"] == "state_refused"


def test_an_unchanged_older_state_is_still_accepted(signed: None, scripted: Scripted) -> None:
    # The known and accepted limit: no database, so an unchanged state can be sent again.
    state = discovered(scripted)
    first = drafted(scripted, state)
    again = drafted(scripted, state)
    assert "error" not in first and "error" not in again


def test_without_a_secret_states_go_unsigned_and_a_warning_is_logged_once(
    scripted: Scripted, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from services import sealed

    monkeypatch.setenv("STATE_SECRET", "")
    monkeypatch.setattr(sealed, "_warned", False)
    with caplog.at_level(logging.WARNING, logger="boardroom"):
        state = discovered(scripted)
        body = drafted(scripted, state)
    assert state["seal"] == "" and "error" not in body
    warnings = [r.message for r in caplog.records if "STATE_SECRET" in r.message]
    assert warnings == ["STATE_SECRET is not set: run states are not signed."]


def test_a_full_run_state_stays_far_under_the_request_limit() -> None:
    from domain.sealing import sealed
    from schemas.state import RunState

    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state = RunState.model_validate({k: v for k, v in data.items() if k != "report"})
    full = sealed(state.model_copy(update={"stage": "revise"}), SIGNING.encode())
    size = len(full.model_dump_json().encode())
    assert size < 4_500_000 / 20  # under a twentieth of the 4.5 MB request limit
