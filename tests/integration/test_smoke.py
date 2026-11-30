"""scripts/smoke.py (Phase 6, item 6): GET checks only, never a model call."""

import json

import pytest
from fastapi.testclient import TestClient

from app import app
from llm.gateway import GatewayModel
from scripts import smoke

client = TestClient(app)


def app_getter(path: str) -> tuple[int, str]:
    response = client.get(path)
    return response.status_code, response.text


@pytest.fixture
def no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> GatewayModel:
        raise AssertionError("the model client was constructed")

    monkeypatch.setattr(GatewayModel, "from_env", staticmethod(refuse))


@pytest.fixture(autouse=True)
def signing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """A deployed server has its signing key; one test below takes it away."""
    monkeypatch.setenv("STATE_SECRET", "fixture-signing-key")


def test_every_check_passes_on_the_app(no_model: None) -> None:
    assert smoke.check(app_getter) == []


def test_a_server_without_its_signing_key_fails_the_smoke_check(
    no_model: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("STATE_SECRET")
    assert smoke.check(app_getter) == [
        "STATE_SECRET is not set on the server, so live runs cannot be signed."
    ]
    monkeypatch.setenv("VERCEL", "1")
    assert client.get("/api/health").json()["state_secret_set"] is False


@pytest.mark.parametrize("mode", ["sample", "lite"])
def test_the_run_mode_is_reported_in_every_mode(
    no_model: None, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("RUN_MODE", mode)
    assert smoke.check(app_getter) == []


def test_a_down_server_gives_a_plain_list() -> None:
    failures = smoke.check(lambda path: (0, ""))
    assert failures == [
        "/api/health did not answer ok (HTTP no answer).",
        "/api/version did not answer with a commit (HTTP no answer).",
        "The start page did not load (HTTP no answer).",
        "The recorded sample replay did not load (HTTP no answer).",
        "The list of recorded samples did not load (HTTP no answer).",
    ]


def test_each_broken_part_is_named(no_model: None) -> None:
    def broken(path: str) -> tuple[int, str]:
        status, text = app_getter(path)
        if path == "/api/health":
            body = json.loads(text)
            body.pop("mode")
            return status, json.dumps(body)
        if path == "/":
            return status, text.replace("Boardroom Twin", "Something else")
        if path == "/api/sample":
            body = json.loads(text)
            body.pop("report")
            body["recorded"] = False
            return status, json.dumps(body)
        return 500, ""

    assert smoke.check(broken) == [
        "/api/health does not report the run mode (RUN_MODE).",
        "/api/version did not answer with a commit (HTTP 500).",
        "The start page title is not Boardroom Twin.",
        "The sample replay is not marked as recorded.",
        "The sample replay is missing: report.",
        "The list of recorded samples did not load (HTTP 500).",
    ]


def test_every_listed_sample_is_checked(no_model: None) -> None:
    import config

    ids = [s["id"] for s in json.loads(config.SAMPLES_INDEX.read_text(encoding="utf-8"))["samples"]]
    asked: list[str] = []

    def broken(path: str) -> tuple[int, str]:
        asked.append(path)
        status, text = app_getter(path)
        if path == "/api/health":
            return status, json.dumps({**json.loads(text), "samples": 9})
        if path == f"/api/sample?id={ids[-1]}":
            return 404, ""
        if path == "/api/samples":
            body = json.loads(text)
            body["samples"][0]["story"] = ""
            return status, json.dumps(body)
        return status, text

    assert smoke.check(broken) == [
        f"/api/health counts 9 samples; the list has {len(ids)}.",
        f"The sample {ids[0]} card is missing: story.",
        f"The sample {ids[-1]} did not load (HTTP 404).",
    ]
    assert [p for p in asked if p.startswith("/api/sample?")] == [
        f"/api/sample?id={i}" for i in ids
    ]


def test_main_exits_1_with_the_list_and_0_when_clean(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(smoke, "http_getter", lambda base: lambda path: (0, ""))
    assert smoke.main(["smoke.py", "http://127.0.0.1:1"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("Smoke check failed:\n- /api/health")
    assert "127.0.0.1" not in out  # the address is never printed
    monkeypatch.setattr(smoke, "http_getter", lambda base: app_getter)
    assert smoke.main(["smoke.py", "http://127.0.0.1:1"]) == 0
    assert smoke.main(["smoke.py"]) == 2
