"""The recorded sample run (data/sample-run.json) and how it is recorded. No model is called:
the live recording is driven here by the stage answers a recorded run replays."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

import config
from domain.sample import replay_responses
from scripts import record_sample
from scripts.record_sample import RecordRefused, recorded, run_brief

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = config.SAMPLE_RUN_PATH
MAX_BYTES = 2 * 1024 * 1024
# Model names look like these; the sample may carry only "main tier" and "fast tier".
MODEL_NAME = re.compile(
    r"\b(?:claude|gemini|gpt|sonnet|haiku|opus|llama|mistral)[-_ ]?\d|models/|\bgpt-", re.I
)


# --- (d) The sample file in the repo ---


def test_the_sample_is_a_complete_recorded_run_under_2_mb() -> None:
    raw = SAMPLE.read_bytes()
    assert len(raw) < MAX_BYTES
    data = json.loads(raw)
    assert data["recorded"] is True and data["seal"] == ""
    assert data["report"]["verdict"]
    assert data["stop"]["stopped"] is True
    assert data["rounds"] and data["claims"]


def test_the_sample_names_no_model_and_holds_no_secret() -> None:
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    assert {s["model"] for s in data["steps"]} <= {"main tier", "fast tier"}
    assert {s["badge"] for s in data["steps"]} <= {"main tier", "fast tier"}
    text = SAMPLE.read_text(encoding="utf-8")
    assert not MODEL_NAME.search(text)
    recorded(json.loads(text))  # every key and address pattern of the recorder, again


def test_the_sample_replays_to_the_report() -> None:
    replay = replay_responses(json.loads(SAMPLE.read_text(encoding="utf-8")))
    assert replay["discover"]["run_id"] and replay["discover"]["case_file"]["client"]
    assert replay["draft"]["claims"] and replay["board"]["round"]
    assert replay["revise"] and replay["revise"][-1]["stop"]["stopped"] is True
    assert replay["report"]["report"]["verdict"]


# --- (c) Recording from a brief: complete runs only ---


def with_states(replay: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """The server's next state with each answer, as a live run gives it: the early stages carry
    their stage and stop decision, and each round the full run state with that round's stop."""
    full = {k: v for k, v in data.items() if k not in ("report", "recorded")}
    for stage in ("discover", "draft", "board"):
        stop = replay[stage].get("stop")
        replay[stage] = {**replay[stage], "state": {"stage": stage, "seal": "", "stop": stop}}
    replay["revise"] = [
        {**r, "state": {**full, "stop": r["stop"], "seal": ""}} for r in replay["revise"]
    ]
    return replay


def replay_post(overrides: dict[str, Any] | None = None) -> Any:  # noqa: ANN401
    """Stage answers from the recorded sample, in order, as the app would give them."""
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    replay = with_states(replay_responses(data), data)
    answers = {**replay, **(overrides or {})}
    calls: list[str] = []

    def post(path: str, body: dict[str, Any]) -> dict[str, Any]:
        calls.append(path)
        name = path.rsplit("/", 1)[-1]
        if name == "revise":
            return answers["revise"][body["round_no"] - 1]
        return answers[name]

    post.calls = calls  # type: ignore[attr-defined]
    return post


def test_a_complete_run_is_recorded(tmp_path: Path) -> None:
    post = replay_post()
    brief = tmp_path / "brief.txt"
    brief.write_text("Client: Acme Rail\nWe need a portal.", encoding="utf-8")
    out = tmp_path / "sample.json"
    code = record_sample.main(
        ["--brief", str(brief), "--confirm-made-up", "--client", "Acme Rail", "--out", str(out)],
        post=post,
    )
    assert code == 0
    assert post.calls == [
        "/api/discover",
        "/api/draft",
        "/api/board",
        "/api/revise",
        "/api/revise",
        "/api/report",
    ]
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["recorded"] is True and data["report"]["verdict"]
    assert {s["model"] for s in data["steps"]} <= {"main tier", "fast tier"}
    assert len(out.read_bytes()) < MAX_BYTES


def test_the_brief_must_be_confirmed_as_made_up(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    brief = tmp_path / "brief.txt"
    brief.write_text("We need a portal.", encoding="utf-8")
    out = tmp_path / "sample.json"
    assert record_sample.main(["--brief", str(brief), "--out", str(out)], post=replay_post()) == 1
    assert "confirm-made-up" in capsys.readouterr().out
    assert not out.exists()


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"draft": {"error": "step_failed", "message": "x"}}, "the draft stage did not complete"),
        (
            {"report": {"error": "state_refused", "message": "x"}},
            "the report stage did not complete",
        ),
        ({"report": {}}, "the report is missing"),
    ],
)
def test_an_incomplete_run_is_refused(override: dict[str, Any], reason: str) -> None:
    with pytest.raises(RecordRefused, match=reason):
        run_brief(replay_post(override), "We need a portal.")


def test_a_failed_revision_round_is_refused() -> None:
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    replay = with_states(replay_responses(data), data)
    failed = {**replay["revise"][0], "failed": {"round": 1, "cause": "service_busy", "reason": "x"}}
    with pytest.raises(RecordRefused, match="revision round 1 did not complete"):
        run_brief(replay_post({"revise": [failed]}), "We need a portal.")


def test_a_loop_that_never_stops_is_refused() -> None:
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    replay = with_states(replay_responses(data), data)
    never = {**replay["revise"][0], "state": {**replay["revise"][0]["state"], "stop": None}}
    with pytest.raises(RecordRefused, match="did not stop"):
        run_brief(replay_post({"revise": [never] * 9}), "We need a portal.")


def test_a_refused_run_writes_nothing(tmp_path: Path) -> None:
    brief = tmp_path / "brief.txt"
    brief.write_text("We need a portal.", encoding="utf-8")
    out = tmp_path / "sample.json"
    post = replay_post({"board": {"error": "step_failed", "message": "x"}})
    code = record_sample.main(
        ["--brief", str(brief), "--confirm-made-up", "--out", str(out)], post=post
    )
    assert code == 1 and not out.exists()
