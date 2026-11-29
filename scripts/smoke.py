"""Smoke check of a running server, with no model call: only GET requests to pages and
endpoints that never reach a model.

Usage: python scripts/smoke.py <base-url>
  e.g. python scripts/smoke.py http://127.0.0.1:8000             (a local server)
       python scripts/smoke.py https://boardroom-twin.vercel.app  (the live app)

Checks /api/health, /api/version, the start page title, the recorded sample replay endpoint,
and that the run mode is reported. Exits 0 when every check passes; otherwise prints a plain
list of what failed and exits 1. It prints no response bodies, keys or addresses.
"""

import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

TIMEOUT_S = 15.0
RUN_MODES = ("auto", "full", "lite", "sample")
TITLE = re.compile(r"<title>\s*Boardroom Twin\b[^<]*</title>", re.I)
SAMPLE_STAGES = ("discover", "draft", "board", "revise", "report")

Getter = Callable[[str], tuple[int, str]]


def http_getter(base_url: str) -> Getter:
    base = base_url.rstrip("/")

    def get(path: str) -> tuple[int, str]:
        request = urllib.request.Request(base + path, headers={"Accept": "*/*"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                return response.status, response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            return error.code, ""
        except (urllib.error.URLError, TimeoutError, OSError):
            return 0, ""

    return get


def as_json(text: str) -> Any:  # noqa: ANN401 - any JSON value
    try:
        return json.loads(text)
    except ValueError:
        return None


def check(get: Getter) -> list[str]:
    """Every failed check, in plain words. Empty means all passed."""
    failures: list[str] = []

    status, text = get("/api/health")
    health = as_json(text) if status == 200 else None
    if not isinstance(health, dict) or health.get("status") != "ok":
        failures.append(f"/api/health did not answer ok (HTTP {status or 'no answer'}).")
        health = {}
    mode = health.get("mode")
    if health and mode not in RUN_MODES:
        failures.append("/api/health does not report the run mode (RUN_MODE).")
    if health and health.get("state_secret_set") is not True:
        failures.append("STATE_SECRET is not set on the server, so live runs cannot be signed.")

    status, text = get("/api/version")
    version = as_json(text) if status == 200 else None
    if not isinstance(version, dict) or not isinstance(version.get("commit"), str):
        failures.append(
            f"/api/version did not answer with a commit (HTTP {status or 'no answer'})."
        )

    status, text = get("/")
    if status != 200:
        failures.append(f"The start page did not load (HTTP {status or 'no answer'}).")
    elif not TITLE.search(text):
        failures.append("The start page title is not Boardroom Twin.")

    status, text = get("/api/sample")
    sample = as_json(text) if status == 200 else None
    if not isinstance(sample, dict):
        failures.append(f"The recorded sample replay did not load (HTTP {status or 'no answer'}).")
    else:
        if sample.get("recorded") is not True:
            failures.append("The sample replay is not marked as recorded.")
        missing = [stage for stage in SAMPLE_STAGES if not sample.get(stage)]
        if missing:
            failures.append(f"The sample replay is missing: {', '.join(missing)}.")
        if health and health.get("sample_available") is not True:
            failures.append("/api/health does not say the sample can be watched.")

    return failures


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[1].startswith(("http://", "https://")):
        sys.stdout.write("Usage: python scripts/smoke.py <base-url>\n")
        return 2
    failures = check(http_getter(argv[1]))
    if failures:
        sys.stdout.write("Smoke check failed:\n")
        sys.stdout.write("".join(f"- {line}\n" for line in failures))
        return 1
    sys.stdout.write("Smoke check passed: health, version, start page, sample replay, run mode.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
