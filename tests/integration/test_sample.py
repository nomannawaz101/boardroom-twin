"""The recorded sample run and RUN_MODE=sample (Phase 6, item 2): no model client is ever built."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import app
from llm.gateway import GatewayModel

client = TestClient(app)
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind-claude-run-2.json"


@pytest.fixture
def no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Building the model client fails the test: nothing here may reach a model."""

    def refuse() -> GatewayModel:
        raise AssertionError("the model client was constructed")

    monkeypatch.setattr(GatewayModel, "from_env", staticmethod(refuse))


def test_the_sample_replays_every_stage_from_the_recording(no_model: None) -> None:
    body = client.get("/api/sample").json()
    assert body["recorded"] is True
    assert body["discover"]["mode"] == "sample"
    assert len(body["draft"]["claims"]) < len(body["revise"][-1]["claims"])  # draft 1 rebuilt
    assert [r["draft_no"] for r in body["revise"]] == [2, 3]
    assert body["revise"][-1]["stop"]["lines"][-1] == (
        "The limit of Revision Editor rounds was reached."
    )
    assert body["report"]["report"]["headline"].startswith("Draft 1 scored")
    labels = {s["label"] for r in body["revise"] for s in r["steps"]}
    assert "Bid Manager" not in labels and "Revision Editor" in labels
    steps = [*body["discover"]["steps"], *body["draft"]["steps"], *body["board"]["steps"]]
    steps += [s for r in body["revise"] for s in r["steps"]]
    assert {s["model"] for s in steps} <= {"main tier", "fast tier"}


def test_health_says_the_sample_can_be_watched(no_model: None) -> None:
    assert client.get("/api/health").json()["sample_available"] is True


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (
            "/api/discover",
            {"client": "x", "country": "Germany", "brief": "y", "confirmed_fake": True},
        ),
        ("/api/draft", {"run_id": "r", "mode": "sample", "brief": "b"}),
        ("/api/board", {"run_id": "r", "mode": "sample", "brief": "b"}),
        ("/api/revise", {"state": {"run_id": "r", "mode": "sample", "brief": "b"}, "round_no": 1}),
    ],
)
def test_sample_mode_refuses_model_stages_before_any_model_client(
    no_model: None, monkeypatch: pytest.MonkeyPatch, path: str, body: dict
) -> None:
    monkeypatch.setenv("RUN_MODE", "sample")
    response = client.post(path, json=body)
    assert response.status_code == 409
    assert response.json() == {
        "error": "live_runs_paused",
        "message": "Live runs are paused. Showing the recorded sample run.",
    }


def test_sample_mode_still_serves_the_recording(
    no_model: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUN_MODE", "sample")
    assert client.get("/api/health").json()["mode"] == "sample"
    assert client.get("/api/sample").json()["recorded"] is True


# --- scripts/record_sample.py ---


def test_recording_replaces_model_names_and_marks_the_run() -> None:
    from scripts.record_sample import recorded

    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["steps"][0]["model"] = "vendor/some-model-name"
    out = recorded(data)
    assert out["recorded"] is True
    assert {s["model"] for s in out["steps"]} <= {"main tier", "fast tier"}


@pytest.mark.parametrize(
    "planted",
    [
        "sk-" + "a" * 24,
        "http://gateway.internal.example:4000/v1",
        "10.0.0.12:4000",
        "Bearer " + "x" * 24,
    ],
)
def test_recording_refuses_a_key_or_a_gateway_address(planted: str) -> None:
    from scripts.record_sample import RecordRefused, recorded

    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["steps"][0]["summary"] = f"note {planted}"
    with pytest.raises(RecordRefused):
        recorded(data)


def test_the_sample_in_the_repo_is_marked_and_clean() -> None:
    import config
    from scripts.record_sample import recorded

    data = json.loads(config.SAMPLE_RUN_PATH.read_text(encoding="utf-8"))
    assert data["recorded"] is True
    recorded(data)  # passes every check again
