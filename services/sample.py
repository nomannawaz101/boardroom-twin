"""The recorded sample run, served with no model call (Phase 6)."""

import json
from typing import Any

import config
from agents.registry import AGENTS
from domain.errors import SampleMissing
from domain.sample import replay_responses


def sample_available() -> bool:
    return config.SAMPLE_RUN_PATH.is_file()


def sample() -> dict[str, Any]:
    """Every stage's answer for the recorded run, for the page to replay."""
    if not sample_available():
        raise SampleMissing()
    data = json.loads(config.SAMPLE_RUN_PATH.read_text(encoding="utf-8"))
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
