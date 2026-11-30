"""Record a sample run, in one of two ways.

1. From a brief file, live: runs the brief through every stage of the app, in this process, on
   the configured models, up to the report. THIS CALLS THE MODELS. It refuses to write unless
   the run is complete: every stage answered, no revision round failed, the revision loop
   stopped, and the report was built.
2. From a run downloaded from the page ("Run data (JSON)").

Either way the file is checked before it is written: the shape of a run state and its report,
that every stage can be replayed, every model name replaced with "main tier" or "fast tier",
nothing that looks like a key or an address, and it is marked as recorded. Prints only what
it checked, never the brief, the run or any model output.

Where it goes: with --id, --title and --story, to data/samples/<id>.json, and the entry in
data/samples/index.json is added or (with --replace) replaced. At most 3 samples: a fourth id
is refused, and so is an id already listed unless --replace is given. The client, country and
verdict label on the entry are read from the recorded run, never typed in. Every refusal about
the id, title, story or the cap comes before any model call. Without --id, the file goes to
--out, or data/sample-run.json (the one sample used when there is no index).

Usage:
  python scripts/record_sample.py --brief <brief.txt> --confirm-made-up
         --id <id> --title "<title>" --story "<one line>" [--replace]
         [--client "<name>"] [--country "<country>"]
  python scripts/record_sample.py <downloaded-run.json> --id <id> --title "<title>"
         --story "<one line>" [--replace]
  python scripts/record_sample.py --brief <brief.txt> --confirm-made-up [--out <file.json>]
  python scripts/record_sample.py <downloaded-run.json> [out.json]
"""

import argparse
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from domain.sample import recorded_state, replay_responses  # noqa: E402
from schemas.samples import SampleEntry, SamplesIndex  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "data" / "sample-run.json"
TIER_NAMES = {"sonnet": "main tier", "haiku": "fast tier"}
MAX_REVISION_ROUNDS = 5  # far above the app's own limit: a loop that never stops is refused
# Anything that looks like a key or a gateway address stops the recording.
FORBIDDEN: dict[str, re.Pattern[str]] = {
    "an api key": re.compile(r"sk-[A-Za-z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{30,}"),
    "a token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|xox[abp]-[A-Za-z0-9-]{10,}"),
    "an authorization header": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}"),
    "a web address": re.compile(r"(?i)\bhttps?://"),
    "a network address": re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b|\blocalhost:\d+"),
}

Post = Callable[[str, dict[str, Any]], dict[str, Any]]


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


# --- A live run from a brief file ---


def answered(body: dict[str, Any], stage: str) -> dict[str, Any]:
    """The stage's answer, or a refusal naming the stage and the error code (never its text)."""
    if not isinstance(body, dict) or "error" in body:
        code = body.get("error", "no answer") if isinstance(body, dict) else "no answer"
        raise RecordRefused(f"the {stage} stage did not complete ({code})")
    return body


def sent(state: dict[str, Any]) -> dict[str, Any]:
    """What the page sends back: the signed token alone, or the state when it is unsigned."""
    return {"seal": state["seal"]} if state.get("seal") else state


def run_brief(post: Post, brief: str, client: str = "", country: str = "") -> dict[str, Any]:
    """Every stage, in order, as the page runs them, then the report. Returns the run as the
    page's "Run data (JSON)" download holds it (the state and its report). Refuses an
    incomplete run."""
    form = {"client": client, "country": country, "brief": brief, "confirmed_fake": True}
    state = answered(post("/api/discover", form), "discover")["state"]
    state = answered(post("/api/draft", sent(state)), "draft")["state"]
    state = answered(post("/api/board", sent(state)), "board")["state"]
    rounds = 0
    while not (state.get("stop") or {}).get("stopped"):
        rounds += 1
        if rounds > MAX_REVISION_ROUNDS:
            raise RecordRefused("the revision loop did not stop")
        body = answered(post("/api/revise", {"state": sent(state), "round_no": rounds}), "revise")
        if body.get("failed"):
            raise RecordRefused(f"revision round {rounds} did not complete")
        state = body["state"]
    report = answered(post("/api/report", sent(state)), "report").get("report")
    if not report:
        raise RecordRefused("the report is missing")
    return {**{k: v for k, v in state.items() if k != "seal"}, "report": report}


def live_post() -> Post:
    """The real app in this process, on the configured models (this makes model calls)."""
    from fastapi.testclient import TestClient

    from app import app

    client = TestClient(app)

    def post(path: str, body: dict[str, Any]) -> dict[str, Any]:
        return client.post(path, json=body).json()

    return post


def write(data: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.write(f"recorded {len(data['steps'])} steps to {out.name}\n")


# --- The index of samples (data/samples/index.json) ---


def read_index(samples_dir: Path) -> list[SampleEntry]:
    path = samples_dir / "index.json"
    if not path.is_file():
        return []
    return SamplesIndex.model_validate_json(path.read_text(encoding="utf-8")).samples


def check_slot(entries: list[SampleEntry], sample_id: str, replace: bool) -> None:
    """Refuses before any model call: an id already listed without --replace, or a new id
    when the index is full."""
    listed = [e.id for e in entries]
    if sample_id in listed and not replace:
        raise RecordRefused(f"the sample {sample_id} exists; add --replace to overwrite it")
    if sample_id not in listed and len(entries) >= config.MAX_SAMPLES:
        raise RecordRefused(
            f"there are already {config.MAX_SAMPLES} samples (the most allowed); "
            "replace one with --id <listed id> --replace"
        )


def entry_for(data: dict, sample_id: str, title: str, story: str) -> SampleEntry:
    """The index entry: id, title and story as given; client, country and verdict label as the
    recorded run holds them."""
    case = data.get("case_file") or {}
    return SampleEntry(
        id=sample_id,
        title=title,
        story=story,
        client=case.get("client") or "",
        country=case.get("country") or "",
        verdict=data["report"]["verdict"],
        file=f"{sample_id}.json",
    )


def write_sample(data: dict, entry: SampleEntry, samples_dir: Path) -> None:
    """The run to <id>.json, then its entry into the index (in place when the id is listed)."""
    entries = read_index(samples_dir)
    write(data, samples_dir / entry.file)
    listed = [e.id for e in entries]
    if entry.id in listed:
        entries[listed.index(entry.id)] = entry
    else:
        entries.append(entry)
    index = SamplesIndex(samples=entries).model_dump()
    text = json.dumps(index, ensure_ascii=False, indent=1) + "\n"
    (samples_dir / "index.json").write_text(text, encoding="utf-8")
    sys.stdout.write(f"index lists {len(entries)} of at most {config.MAX_SAMPLES} samples\n")


def sample_meta(args: argparse.Namespace) -> tuple[str, str, str] | None:
    """--id, --title and --story together (checked by the index's own rules), or none."""
    given = [args.id, args.title, args.story]
    if not any(given):
        if args.replace:
            raise RecordRefused("--replace needs --id")
        return None
    if not all(given):
        raise RecordRefused("--id, --title and --story go together")
    probe = SampleEntry(
        id=args.id,
        title=args.title,
        story=args.story,
        client="-",
        verdict="-",
        file=f"{args.id}.json",
    )
    return probe.id, probe.title, probe.story


def refusal(error: Exception) -> str:
    """A short reason. A pydantic error names the fields only, never the values given."""
    errors = getattr(error, "errors", None)
    if callable(errors):
        fields = sorted({str(e["loc"][0]) for e in errors() if e.get("loc")})
        return "check " + ", ".join(fields) if fields else "the sample details are not valid"
    return str(error)


def main(
    argv: list[str] | None = None, post: Post | None = None, samples_dir: Path | None = None
) -> int:
    parser = argparse.ArgumentParser(description="Record a sample run.")
    parser.add_argument("run", nargs="?", help="a run downloaded from the page")
    parser.add_argument("out", nargs="?", help="where to write (default data/sample-run.json)")
    parser.add_argument("--brief", help="a made-up brief to run live (calls the models)")
    parser.add_argument("--client", default="", help="the client name (else read from the brief)")
    parser.add_argument(
        "--country", default="", help="the client's country (else read from the brief)"
    )
    parser.add_argument("--out", dest="out_option", help="where to write")
    parser.add_argument(
        "--confirm-made-up",
        action="store_true",
        help="confirm the brief uses made-up or public data only (required with --brief)",
    )
    parser.add_argument("--id", help="the sample's id: lower-case words joined by hyphens")
    parser.add_argument("--title", help="the title on the sample's card")
    parser.add_argument("--story", help="one line on the sample's card")
    parser.add_argument("--replace", action="store_true", help="overwrite the sample with this id")
    args = parser.parse_args(argv)
    out = Path(args.out_option or args.out or DEFAULT_OUT)
    folder = samples_dir or config.SAMPLES_DIR
    try:
        meta = sample_meta(args)
        if meta:
            if args.out_option or args.out:
                raise RecordRefused("--id writes to data/samples; leave out the output file")
            check_slot(read_index(folder), meta[0], args.replace)
        if args.brief:
            if not args.confirm_made_up:
                raise RecordRefused("add --confirm-made-up: the brief must be made up or public")
            brief = Path(args.brief).read_text(encoding="utf-8")
            data = run_brief(post or live_post(), brief, args.client, args.country)
        elif args.run:
            data = json.loads(Path(args.run).read_text(encoding="utf-8"))
        else:
            parser.print_usage(sys.stdout)
            return 1
        data = recorded(data)
        if meta:
            write_sample(data, entry_for(data, *meta), folder)
            return 0
    except (RecordRefused, ValueError, OSError) as error:
        sys.stdout.write(f"refused: {refusal(error)}\n")
        return 1
    write(data, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
