"""Runs before any test module imports config, so tests never read the laptop's settings file."""

import os

os.environ["BOARDROOM_SKIP_ENV_FILE"] = "1"
os.environ["LITELLM_MODEL"] = "fake-main"
os.environ["LITELLM_MODEL_FAST"] = "fake-fast"
os.environ["PUBLIC_TOOLS"] = "off"  # no network in tests; tool tests switch it on
# Unsigned states by default, so stage tests can post a state they built; the signing tests
# switch it on. Never honoured on Vercel.
os.environ["STATE_SIGNING"] = "off"
os.environ.pop("VERCEL", None)
os.environ.pop("STATE_SECRET", None)


import pytest  # noqa: E402 - after the settings above, before any app import


@pytest.fixture(autouse=True)
def fresh_pacing() -> None:
    """Every test starts with no run's pacing shared from an earlier test."""
    from llm.pacing import forget_all

    forget_all()


JITTER_SEED = 6  # retry jitter is seeded, so every wait in a test is known in advance


def jitters(count: int) -> list[float]:
    """The first `count` retry jitters a test will see (the same seeded sequence)."""
    import random

    import config

    seeded = random.Random(JITTER_SEED)
    return [seeded.uniform(0.0, config.RETRY_JITTER_S) for _ in range(count)]


@pytest.fixture(autouse=True)
def seeded_jitter(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retry waits keep their 0 to 1 s jitter in tests, from a fixed seed."""
    import random

    from llm import client

    monkeypatch.setattr(client, "random", random.Random(JITTER_SEED))
