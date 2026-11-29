"""The optional passcode for live runs (Phase 6, item 3). Fake model only."""

import logging

import pytest

from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, form, reply_json

PASS = "fixture-pass-7"  # a test value
WRONG = {
    "error": "bad_passcode",
    "message": "That passcode is not right. The recorded sample run is free to watch.",
}


@pytest.fixture
def with_passcode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PASSCODE", PASS)


def test_the_right_passcode_lets_a_live_run_start(with_passcode: None, scripted: Scripted) -> None:
    model = scripted.load([reply_json(NORTHWIND_CASE)])
    response = client.post("/api/discover", json=form(), headers={"X-Passcode": PASS})
    assert response.status_code == 200 and "error" not in response.json()
    assert len(model.requests) == 1


@pytest.mark.parametrize("headers", [{}, {"X-Passcode": "nope"}, {"X-Passcode": PASS + "x"}])
def test_a_wrong_or_missing_passcode_is_refused_before_any_model_call(
    with_passcode: None, scripted: Scripted, headers: dict[str, str]
) -> None:
    model = scripted.load([reply_json(NORTHWIND_CASE)])
    response = client.post("/api/discover", json=form(), headers=headers)
    assert response.status_code == 403
    assert response.json() == WRONG
    assert model.requests == []


@pytest.mark.parametrize("path", ["/api/draft", "/api/board", "/api/board/retry", "/api/revise"])
def test_every_model_stage_needs_the_passcode(
    with_passcode: None, scripted: Scripted, path: str
) -> None:
    response = client.post(path, json={})
    assert response.status_code == 403 and response.json() == WRONG


def test_no_passcode_set_changes_nothing(scripted: Scripted) -> None:
    scripted.load([reply_json(NORTHWIND_CASE)])
    assert client.post("/api/discover", json=form()).status_code == 200
    assert client.get("/api/health").json()["passcode_required"] is False


def test_the_sample_never_needs_the_passcode(with_passcode: None) -> None:
    assert client.get("/api/sample").json()["recorded"] is True
    assert client.get("/api/health").json()["passcode_required"] is True


def test_the_passcode_never_reaches_the_logs_or_the_reply(
    with_passcode: None, scripted: Scripted, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    scripted.load([reply_json(NORTHWIND_CASE)])
    client.post("/api/discover", json=form(), headers={"X-Passcode": "guess-123"})
    ok = client.post("/api/discover", json=form(), headers={"X-Passcode": PASS})
    assert PASS not in caplog.text and "guess-123" not in caplog.text
    assert PASS not in ok.text
    assert PASS not in client.get("/api/health").text
