"""Runs before any test module imports config, so tests never read the laptop's settings file."""

import os

os.environ["BOARDROOM_SKIP_ENV_FILE"] = "1"
os.environ["LITELLM_MODEL"] = "fake-main"
os.environ["LITELLM_MODEL_FAST"] = "fake-fast"
os.environ["PUBLIC_TOOLS"] = "off"  # no network in tests; tool tests switch it on


import pytest  # noqa: E402 - after the settings above, before any app import


@pytest.fixture(autouse=True)
def fresh_pacing() -> None:
    """Every test starts with no run's pacing shared from an earlier test."""
    from llm.pacing import forget_all

    forget_all()
