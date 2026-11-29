"""Requirements completeness (item 4): code's count, a long brief read in parts, the cap,
must-style first, and the truthful coverage line. Fake model only."""

import json
import re
from pathlib import Path

import config
from domain.report import requirements_number
from domain.requirements import (
    brief_chunks,
    coverage_line,
    coverage_note,
    must_first,
    requirement_candidates,
)
from schemas.case_file import CaseFile, Requirement
from schemas.state import RunState
from tests.fixtures import briefs
from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, reply_json

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MERIDIAN = (FIXTURES / "briefs" / "meridian-brief.txt").read_text(encoding="utf-8")
CASE = {**NORTHWIND_CASE, "requirements": NORTHWIND_CASE["requirements"][:0]}


def part_answer(part: str) -> dict:
    """What a fake fast-tier model answers for one part: up to 6 requirement sentences of that
    part, each quoted word for word."""
    found = []
    for line in part.splitlines():
        sentence = line.strip(" -*").strip()
        if re.search(r"\b(must|should|need|require|support|provide|ensure)\b", sentence, re.I):
            found.append({"text": sentence[:80], "kind": "constraint", "quote": sentence})
        if len(found) == config.CHUNK_REQUIREMENTS:
            break
    return {"requirements": found, "systems": []}


def test_code_counts_requirement_sentences() -> None:
    assert requirement_candidates(MERIDIAN) > 40
    assert requirement_candidates("We want a portal. It must show claims. It should be fast.") == 2
    brief = "## 3. Scope\n- Order intake\n- Carrier allocation\n\nThe team is small."
    assert requirement_candidates(brief) == 2  # list items under a numbered heading


def test_a_long_brief_splits_at_headings_into_parts_of_at_most_3500() -> None:
    parts = brief_chunks(MERIDIAN)
    assert len(parts) == 4
    assert all(len(p) <= config.CHUNK_CHARS for p in parts)
    assert "".join(p.replace("\n", "") for p in parts) == MERIDIAN.replace("\n", "")
    assert brief_chunks(briefs.NORTHWIND) == [briefs.NORTHWIND.strip()]


def test_the_meridian_brief_is_read_in_parts_and_merged(scripted: Scripted) -> None:
    parts = brief_chunks(MERIDIAN)
    model = scripted.load(
        [reply_json(CASE), reply_json(CASE), *(reply_json(part_answer(p)) for p in parts)]
    )
    body = {"client": "", "country": "", "brief": MERIDIAN, "confirmed_fake": True}
    found = client.post("/api/discover", json=body).json()
    assert "error" not in found, found
    case = found["case_file"]
    # Every part went to the fast tier, with its number.
    part_calls = model.requests[2:]
    assert len(part_calls) == len(parts) == 4
    assert all(r.model == "fake-fast" for r in part_calls)
    assert all('"part": "' in r.messages[-1]["content"] for r in part_calls)
    requirements = case["requirements"]
    assert 12 <= len(requirements) <= config.MAX_REQUIREMENTS
    assert [r["id"] for r in requirements] == [f"R{n}" for n in range(1, len(requirements) + 1)]
    assert all(r["quote"] in MERIDIAN for r in requirements)
    assert case["requirement_candidates"] == requirement_candidates(MERIDIAN)
    step = next(s for s in found["steps"] if "in parts" in s["label"])
    assert "4 parts" in step["summary"]


def test_at_most_24_requirements_must_style_first() -> None:
    mixed = [
        Requirement(id="", text=f"nice {n}", kind="goal", quote=f"would be nice {n}")
        for n in range(20)
    ]
    musts = [
        Requirement(id="", text=f"must {n}", kind="constraint", quote=f"must do {n}")
        for n in range(10)
    ]
    ordered = must_first([*mixed, *musts])
    assert [r.text for r in ordered[:10]] == [f"must {n}" for n in range(10)]
    assert len(ordered[: config.MAX_REQUIREMENTS]) == 24


def test_the_coverage_tile_speaks_of_extracted_requirements_only() -> None:
    reqs = [
        Requirement(id=f"R{n}", text=f"need {n}", kind="goal", quote=f"q{n}") for n in range(1, 11)
    ]
    assert coverage_line(reqs, []) == "0 of 10 extracted requirements covered"
    assert coverage_note(10, 66) == (
        "The brief may contain more requirements: about 66 requirement sentences were found."
    )
    assert coverage_note(10, 16) == ""  # 10 is at least 60 percent of 16
    assert coverage_note(10, 0) == ""
    state = RunState(
        run_id="r",
        brief=MERIDIAN,
        case_file=CaseFile(is_brief=True, requirements=reqs, requirement_candidates=66),
    )
    [tile] = requirements_number(state)
    assert tile.value == "0 of 10 extracted requirements covered"
    assert tile.note.startswith("The brief may contain more requirements")
    # The live run said "10 of 10 covered" for a brief with many more.
    run = json.loads((FIXTURES / "meridian-gemini-run.json").read_text(encoding="utf-8"))
    assert requirement_candidates(run["brief"]) * config.REQUIREMENT_SHARE > 10
