"""Prompt examples stay neutral: no wording tied to one sample client or industry.

A claim-number example once made a utilities proposal say "access to a claim requires a secure
link". Examples in the prompts must fit any client.
"""

import re
from pathlib import Path

import pytest

PROMPTS = sorted((Path(__file__).resolve().parents[2] / "agents" / "prompts").glob("*.md"))
SAMPLE_WORDING = re.compile(
    r"insurance|freight|credit union|claim number|policy number|secure link|claims operations"
    r"|lending|northwind|harbor|summit ridge|brightwater|utilit",
    re.IGNORECASE,
)


@pytest.mark.parametrize("prompt", PROMPTS, ids=[p.stem for p in PROMPTS])
def test_prompt_examples_are_not_tied_to_one_sample(prompt: Path) -> None:
    found = SAMPLE_WORDING.findall(prompt.read_text(encoding="utf-8"))
    assert not found, f"{prompt.name}: {found}"
