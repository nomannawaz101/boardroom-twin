"""Turn a downloaded run JSON into the recorded sample run (data/sample-run.json).

It checks the shape (a run state and its report), replaces every model name with "main tier"
or "fast tier", marks the run as recorded, and refuses a file that contains anything that
looks like a key or a gateway address. Prints only what it checked, never the file's text.

Usage: python scripts/record_sample.py <downloaded-run.json> [out.json]
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from domain.sample import recorded_state, replay_responses  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "data" / "sample-run.json"
TIER_NAMES = {"sonnet": "main tier", "haiku": "fast tier"}
# Anything that looks like a key or a gateway address stops the recording.
FORBIDDEN: dict[str, re.Pattern[str]] = {
    "an api key": re.compile(r"sk-[A-Za-z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{30,}"),
    "a token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|xox[abp]-[A-Za-z0-9-]{10,}"),
    "an authorization header": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}"),
    "a web address": re.compile(r"(?i)\bhttps?://"),
    "a network address": re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b|\blocalhost:\d+"),
}


class RecordRefused(Exception):
    pass


def recorded(data: dict) -> dict:
    """The run as the sample: shape checked, model names replaced, marked as recorded."""
    if not isinstance(data, dict) or "report" not in data:
        raise RecordRefused("not a downloaded run: the report is missing")
    for step in data.get("steps", []):
        tier = TIER_NAMES.get(step.get("tier"), "main tier")
        step["model"] = tier
        step["badge"] = tier
    data = data | {"recorded": True, "seal": "", "stage": None}
    recorded_state(data)  # the run state's shape
    replay_responses(data)  # and every stage can be rebuilt from it
    text = json.dumps(data)
    found = [name for name, pattern in FORBIDDEN.items() if pattern.search(text)]
    if found:
        raise RecordRefused("the file contains " + ", ".join(found))
    return data


def main() -> int:
    if len(sys.argv) < 2:
        sys.stdout.write("usage: python scripts/record_sample.py <run.json> [out.json]\n")
        return 1
    source = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
    try:
        data = recorded(json.loads(source.read_text(encoding="utf-8")))
    except (RecordRefused, ValueError) as error:
        sys.stdout.write(f"refused: {error}\n")
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.write(f"recorded {len(data['steps'])} steps to {out.name}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
