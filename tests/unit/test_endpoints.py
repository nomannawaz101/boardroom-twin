import json

import pytest
from fastapi.testclient import TestClient

import config
from app import app

client = TestClient(app)


def test_page_shows_product_name() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert config.APP_NAME in response.text


def test_stylesheet_is_served() -> None:
    assert client.get("/static/css/style.css").status_code == 200


def test_health_reports_mode_features_and_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUN_MODE", "sample")
    body = client.get("/api/health").json()
    assert body == {
        "status": "ok",
        "mode": "sample",
        "features": config.FEATURES,
        "version": config.APP_VERSION,
        "agents": 14,
        "tools": 3,
        "active_agents": 6,  # BA, Solution Architect, Delivery Manager, Risk & Compliance, PW, RE
        "public_tools": [],  # PUBLIC_TOOLS is off in tests
        "sample_available": True,  # data/samples (and data/sample-run.json) are in the repo
        "samples": len(json.loads(config.SAMPLES_INDEX.read_text(encoding="utf-8"))["samples"]),
        "passcode_required": False,  # PASSCODE is empty by default
        "state_secret_set": False,  # no STATE_SECRET in tests (never its value)
        "models": {"main": "fake-main", "fast": "fake-fast"},
    }


def test_health_names_gateway_models_by_tier(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LITELLM_MODEL", "test-sonnet-model")
    monkeypatch.setenv("LITELLM_MODEL_FAST", "test-haiku-model")
    assert client.get("/api/health").json()["models"] == {"main": "Sonnet", "fast": "Haiku"}


def test_unknown_run_mode_falls_back_to_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUN_MODE", "turbo")
    assert client.get("/api/health").json()["mode"] == config.DEFAULT_RUN_MODE


def test_version_uses_deployed_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(config.COMMIT_ENV_VAR, "abc123")
    assert client.get("/api/version").json() == {"commit": "abc123"}


def test_version_without_commit_says_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(config.COMMIT_ENV_VAR, raising=False)
    assert client.get("/api/version").json() == {"commit": config.UNKNOWN_COMMIT}


def test_health_counts_only_the_agents_a_run_uses_today() -> None:
    from agents.registry import active_agent_count, registered_count

    body = client.get("/api/health").json()
    assert body["active_agents"] == active_agent_count() < registered_count()
