"""The recorded sample runs, served with no model call (Phase 6, Phase 8b).

data/samples/index.json lists up to config.MAX_SAMPLES recorded runs, one file each in
data/samples. Without an index, data/sample-run.json is the one sample, as before. Nothing here
knows any sample by name: every id, title, client and country comes from the index.
"""

import json
from pathlib import Path
from typing import Any

import config
from agents.registry import AGENTS
from domain.errors import SampleMissing, SampleUnknown
from domain.sample import replay_responses
from schemas.samples import SampleCard, SampleEntry, SamplesIndex


def samples_index() -> list[SampleEntry]:
    """The index's entries, in order; none when there is no index."""
    if not config.SAMPLES_INDEX.is_file():
        return []
    raw = json.loads(config.SAMPLES_INDEX.read_text(encoding="utf-8"))
    return SamplesIndex.model_validate(raw).samples


def sample_cards() -> list[SampleCard]:
    """What the start page shows for each sample: never a run body."""
    return [SampleCard.model_validate(e.model_dump(exclude={"file"})) for e in samples_index()]


def sample_count() -> int:
    """How many recorded runs a visitor can watch (the default file counts when no index)."""
    entries = samples_index()
    if entries:
        return sum(1 for e in entries if (config.SAMPLES_DIR / e.file).is_file())
    return 1 if config.SAMPLE_RUN_PATH.is_file() else 0


def sample_available() -> bool:
    return sample_count() > 0


def sample_path(sample_id: str | None) -> Path:
    """The file for an id from the index; with no id, the first indexed sample, else the
    default file. The path always comes from the index, never from the request."""
    entries = samples_index()
    if sample_id is None:
        return config.SAMPLES_DIR / entries[0].file if entries else config.SAMPLE_RUN_PATH
    for entry in entries:
        if entry.id == sample_id:
            return config.SAMPLES_DIR / entry.file
    raise SampleUnknown()


def sample(sample_id: str | None = None) -> dict[str, Any]:
    """Every stage's answer for a recorded run, for the page to replay."""
    path = sample_path(sample_id)
    if not path.is_file():
        raise SampleMissing()
    data = json.loads(path.read_text(encoding="utf-8"))
    return with_display_labels(replay_responses(data))


def with_display_labels(responses: dict[str, Any]) -> dict[str, Any]:
    """Step labels as the registry names each agent today (a run recorded earlier may carry
    older names)."""
    stages = [responses["discover"], responses["draft"], responses["board"], *responses["revise"]]
    for stage in stages:
        for step in stage["steps"]:
            if step["agent"] in AGENTS:
                step["label"] = AGENTS[step["agent"]].label
    return responses
