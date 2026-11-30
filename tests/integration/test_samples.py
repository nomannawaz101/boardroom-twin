"""The recorded sample runs a visitor can choose from (Phase 8b): data/samples/index.json, every
sample it lists, GET /api/samples, GET /api/sample?id=, the health count, the fallback to
data/sample-run.json, and recording with --id. No model is called anywhere here."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import config
from app import app
from domain.sample import replay_responses
from schemas.samples import SampleCard, SamplesIndex
from scripts import record_sample
from scripts.record_sample import recorded
from tests.integration.test_sample import no_model  # noqa: F401 (a fixture)
from tests.integration.test_sample_file import MAX_BYTES, MODEL_NAME, replay_post

client = TestClient(app)
INDEX = json.loads(config.SAMPLES_INDEX.read_text(encoding="utf-8"))
ENTRIES = INDEX["samples"]
IDS = [e["id"] for e in ENTRIES]
CARD_FIELDS = set(SampleCard.model_fields)


def run_of(entry: dict[str, Any]) -> dict[str, Any]:
    return json.loads((config.SAMPLES_DIR / entry["file"]).read_text(encoding="utf-8"))


# --- The index ---


def test_the_index_follows_its_schema() -> None:
    index = SamplesIndex.model_validate(INDEX)
    assert 1 <= len(index.samples) <= config.MAX_SAMPLES == 3
    assert len(set(IDS)) == len(IDS)
    for entry in index.samples:
        assert entry.file == f"{entry.id}.json"
        assert "\n" not in entry.story  # one line
    # Every file in data/samples is listed; nothing stray is served or kept.
    on_disk = {p.name for p in config.SAMPLES_DIR.iterdir()} - {"index.json"}
    assert on_disk == {e["file"] for e in ENTRIES}


@pytest.mark.parametrize(
    "bad",
    [
        {"samples": [{**ENTRIES[0], "file": "../sample-run.json"}]},
        {"samples": [{**ENTRIES[0], "id": "Not An Id", "file": "Not An Id.json"}]},
        {"samples": [ENTRIES[0], ENTRIES[0]]},
        {"samples": [{**ENTRIES[0], "id": f"s{n}", "file": f"s{n}.json"} for n in range(4)]},
        {"samples": [{k: v for k, v in ENTRIES[0].items() if k != "title"}]},
    ],
)
def test_the_schema_refuses_a_bad_index(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        SamplesIndex.model_validate(bad)


# --- Every sample in the index ---


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_each_sample_is_a_complete_recorded_run(entry: dict[str, Any]) -> None:
    path = config.SAMPLES_DIR / entry["file"]
    raw = path.read_bytes()
    assert len(raw) < MAX_BYTES
    data = json.loads(raw)
    assert data["recorded"] is True and data["seal"] == ""
    assert data["stop"]["stopped"] is True and data["rounds"] and data["claims"]


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_each_sample_names_no_model_and_holds_no_secret(entry: dict[str, Any]) -> None:
    text = (config.SAMPLES_DIR / entry["file"]).read_text(encoding="utf-8")
    data = json.loads(text)
    assert {s["model"] for s in data["steps"]} <= {"main tier", "fast tier"}
    assert {s["badge"] for s in data["steps"]} <= {"main tier", "fast tier"}
    assert not MODEL_NAME.search(text)
    recorded(data)  # every key and address pattern of the recorder, again


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_each_sample_replays_to_a_full_report(entry: dict[str, Any]) -> None:
    data = run_of(entry)
    replay = replay_responses(data)
    assert replay["recorded"] is True
    assert replay["discover"]["case_file"]["client"]
    assert replay["draft"]["claims"] and replay["board"]["round"]
    assert replay["revise"] and replay["revise"][-1]["stop"]["stopped"] is True
    report = replay["report"]["report"]
    assert report["verdict"] and report["headline"]
    # Counts match: one replayed round per revision, one vote per board round.
    assert len(replay["revise"]) == len(data["revisions"]) == len(data["rounds"]) - 1


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_each_card_says_what_its_run_holds(entry: dict[str, Any]) -> None:
    """The client, country and verdict label on a card are the run's own, decided by code."""
    data = run_of(entry)
    assert entry["client"] == data["case_file"]["client"]
    assert entry["country"] == (data["case_file"].get("country") or "")
    assert entry["verdict"] == data["report"]["verdict"]


# --- GET /api/samples and GET /api/sample?id= ---


def test_the_list_holds_the_cards_only(no_model: None) -> None:  # noqa: F811
    response = client.get("/api/samples")
    assert response.status_code == 200
    cards = response.json()["samples"]
    assert [c["id"] for c in cards] == IDS
    for card, entry in zip(cards, ENTRIES, strict=True):
        assert set(card) == CARD_FIELDS  # no file name, no run body
        assert card == {k: entry[k] for k in CARD_FIELDS}
    assert len(response.content) < 4096


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_each_sample_replays_by_id(entry: dict[str, Any], no_model: None) -> None:  # noqa: F811
    body = client.get("/api/sample", params={"id": entry["id"]}).json()
    assert body["recorded"] is True
    assert body["discover"]["mode"] == "sample"
    assert body["discover"]["case_file"]["client"] == entry["client"]
    assert body["report"]["report"]["verdict"] == entry["verdict"]
    steps = [s for stage in ("discover", "draft", "board") for s in body[stage]["steps"]]
    assert {s["model"] for s in steps} <= {"main tier", "fast tier"}


def test_the_same_code_path_as_the_default_replay(no_model: None) -> None:  # noqa: F811
    """With no id, the first sample: the same answer as asking for it by id."""
    first = client.get("/api/sample", params={"id": IDS[0]}).json()
    assert client.get("/api/sample").json() == first


@pytest.mark.parametrize("unknown", ["no-such-sample", "../sample-run", "index", "", "A" * 500])
def test_an_unknown_id_is_a_plain_404(unknown: str, no_model: None) -> None:  # noqa: F811
    response = client.get("/api/sample", params={"id": unknown})
    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "sample_unknown"
    assert body["message"] == (
        "There is no recorded sample run with that name. Please choose one from the list."
    )
    if unknown:
        assert unknown not in response.text  # the request is never echoed back


def test_health_counts_the_samples(no_model: None) -> None:  # noqa: F811
    health = client.get("/api/health").json()
    assert health["samples"] == len(ENTRIES)
    assert health["sample_available"] is True


# --- No index: data/sample-run.json is the one sample, as before ---


@pytest.fixture
def no_index(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(config, "SAMPLES_INDEX", tmp_path / "missing" / "index.json")


def test_without_an_index_the_default_sample_still_plays(
    no_index: None,
    no_model: None,  # noqa: F811
) -> None:
    assert client.get("/api/samples").json() == {"samples": []}
    body = client.get("/api/sample").json()
    default = replay_responses(json.loads(config.SAMPLE_RUN_PATH.read_text(encoding="utf-8")))
    assert body["recorded"] is True
    assert body["report"]["report"]["verdict"] == default["report"]["report"]["verdict"]
    assert client.get("/api/health").json()["samples"] == 1
    assert client.get("/api/sample", params={"id": "anything"}).status_code == 404


def test_without_any_sample_nothing_plays(
    no_index: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    no_model: None,  # noqa: F811
) -> None:
    monkeypatch.setattr(config, "SAMPLE_RUN_PATH", tmp_path / "none.json")
    health = client.get("/api/health").json()
    assert health["samples"] == 0 and health["sample_available"] is False
    response = client.get("/api/sample")
    assert response.status_code == 404 and response.json()["error"] == "sample_missing"


def test_a_listed_sample_whose_file_is_gone_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    no_model: None,  # noqa: F811
) -> None:
    (tmp_path / "index.json").write_text(json.dumps({"samples": ENTRIES[:1]}), encoding="utf-8")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(config, "SAMPLES_INDEX", tmp_path / "index.json")
    assert client.get("/api/health").json()["samples"] == 0
    response = client.get("/api/sample", params={"id": IDS[0]})
    assert response.status_code == 404 and response.json()["error"] == "sample_missing"


# --- Recording with --id, --title and --story ---


def a_brief(tmp_path: Path) -> Path:
    brief = tmp_path / "brief.txt"
    brief.write_text("Client: Acme Rail\nWe need a portal.", encoding="utf-8")
    return brief


def record(tmp_path: Path, folder: Path, *extra: str) -> tuple[int, Any]:  # noqa: ANN401
    post = replay_post()
    argv = ["--brief", str(a_brief(tmp_path)), "--confirm-made-up", *extra]
    return record_sample.main(argv, post=post, samples_dir=folder), post


def listed(folder: Path) -> list[dict[str, Any]]:
    return json.loads((folder / "index.json").read_text(encoding="utf-8"))["samples"]


def test_a_sample_is_recorded_into_the_index(tmp_path: Path) -> None:
    folder = tmp_path / "samples"
    code, post = record(tmp_path, folder, "--id", "rail-portal", "--title", "Rail", "--story", "A")
    assert code == 0 and len(post.calls) == 6
    data = json.loads((folder / "rail-portal.json").read_text(encoding="utf-8"))
    assert data["recorded"] is True
    [entry] = listed(folder)
    assert entry == {
        "id": "rail-portal",
        "title": "Rail",
        "story": "A",
        "client": data["case_file"]["client"],
        "country": data["case_file"].get("country") or "",
        "verdict": data["report"]["verdict"],
        "file": "rail-portal.json",
    }
    SamplesIndex.model_validate({"samples": listed(folder)})


def test_an_existing_id_needs_replace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "samples"
    record(tmp_path, folder, "--id", "one", "--title", "First", "--story", "A")
    before = (folder / "one.json").read_bytes()
    code, post = record(tmp_path, folder, "--id", "one", "--title", "Second", "--story", "B")
    assert code == 1 and post.calls == []  # refused before any model call
    assert "--replace" in capsys.readouterr().out
    assert (folder / "one.json").read_bytes() == before
    assert listed(folder)[0]["title"] == "First"
    code, _ = record(
        tmp_path, folder, "--id", "one", "--title", "Second", "--story", "B", "--replace"
    )
    assert code == 0
    assert [(e["id"], e["title"]) for e in listed(folder)] == [("one", "Second")]


def test_at_most_three_samples(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "samples"
    for n in range(config.MAX_SAMPLES):
        assert record(tmp_path, folder, "--id", f"s{n}", "--title", "T", "--story", "S")[0] == 0
    code, post = record(tmp_path, folder, "--id", "s9", "--title", "T", "--story", "S")
    assert code == 1 and post.calls == []
    assert "already 3 samples" in capsys.readouterr().out
    assert not (folder / "s9.json").exists()
    assert len(listed(folder)) == config.MAX_SAMPLES
    # Replacing a listed one is still allowed when the index is full.
    assert (
        record(tmp_path, folder, "--id", "s1", "--title", "New", "--story", "S", "--replace")[0]
        == 0
    )
    assert [e["title"] for e in listed(folder)] == ["T", "New", "T"]


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        (["--id", "x", "--title", "T"], "go together"),
        (["--title", "T", "--story", "S"], "go together"),
        (["--replace"], "--replace needs --id"),
        (["--id", "Bad Id", "--title", "T", "--story", "S"], "check id"),
        (["--id", "x", "--title", "T", "--story", "S" * 500], "check story"),
        (["--id", "x", "--title", "T", "--story", "S", "--out", "o.json"], "leave out the output"),
    ],
)
def test_bad_sample_details_are_refused_before_any_model_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], extra: list[str], reason: str
) -> None:
    folder = tmp_path / "samples"
    code, post = record(tmp_path, folder, *extra)
    assert code == 1 and post.calls == []
    out = capsys.readouterr().out
    assert reason in out and "S" * 50 not in out  # names the field, never echoes the value
    assert not folder.exists()


def test_the_old_refusals_still_hold_with_an_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "samples"
    post = replay_post({"board": {"error": "step_failed", "message": "x"}})
    argv = ["--brief", str(a_brief(tmp_path)), "--confirm-made-up"]
    argv += ["--id", "x", "--title", "T", "--story", "S"]
    assert record_sample.main(argv, post=post, samples_dir=folder) == 1
    assert "the board stage did not complete" in capsys.readouterr().out
    assert not folder.exists()
    argv = ["--brief", str(a_brief(tmp_path)), "--id", "x", "--title", "T", "--story", "S"]
    assert record_sample.main(argv, post=replay_post(), samples_dir=folder) == 1
    assert "confirm-made-up" in capsys.readouterr().out
