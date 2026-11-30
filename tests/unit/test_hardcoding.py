"""Hard-coding audit (Phase 9, item 7): the application source, prompts, labels and static
files must not default to a sample's client or country, a country or a contract type, must
name the fictional firm only where it is meant to appear, and prompt examples must hold no value
a model could copy into an answer.

Scanned: the tracked files of the app (Python, prompts, static pages, scripts). Not scanned:
tests, fixtures, docs, the recorded samples (data/sample-run.json and data/samples) and the
sample-card definitions (static/sample/briefs.json), where sample values are the point.
"""

import json
import re
import subprocess
from pathlib import Path

import config

ROOT = Path(__file__).resolve().parents[2]
NOT_SCANNED = (
    "tests/",
    "docs/",
    "design/",
    "data/sample-run.json",
    "data/samples/",
    "static/sample/",
    "PLAN.md",
)
SCANNED_SUFFIXES = (".py", ".md", ".js", ".mjs", ".html", ".css", ".json", ".txt")

# Where a sample's client or country may appear, and why. Each entry: (file, text on the line).
SAMPLE_ALLOWED = {
    # The stale-value guard and the leaked-name check compare against these names on purpose.
    ("config.py", "SAMPLE_CLIENTS = "): "stale form values and leaked names are spotted by them",
    ("config.py", "SAMPLE_COUNTRIES = "): "a sample's country left on the form is spotted by it",
}
# Where the fictional firm's name may appear, and why.
FIRM_ALLOWED = {
    ("config.py", "FIRM_NAME = "): "the one Python constant for the firm's name",
    ("static/js/labels.js", "export const FIRM_NAME = "): "the one page constant",
    ("static/index.html", ""): "the page's own brand line, intro and footer",
    ("agents/prompts/", ""): "each agent's role and rules: the agents work for the firm",
}

SAMPLE_NAMES = (*config.SAMPLE_CLIENTS, "Northwind", "Harbor Freight", "Summit Ridge")
COUNTRY_WORDS = "|".join(re.escape(c) for c in (*config.COUNTRIES, *config.COUNTRY_ALIASES))
COUNTRY_DEFAULT = re.compile(
    rf"(?:selected>\s*(?:{COUNTRY_WORDS})\s*<"
    rf"|(?:country\w*|default\w*)\s*[:=]\s*[\"'](?:{COUNTRY_WORDS})[\"']"
    rf"|\bor\s+[\"'](?:{COUNTRY_WORDS})[\"']"
    rf"|get\([^)]*,\s*[\"'](?:{COUNTRY_WORDS})[\"']\))",
    re.IGNORECASE,
)
# A default in code (contract_type = "tm") or a value in a JSON example ("contract_type": "tm").
# A prompt line that lists the allowed values is a definition, not a default.
CONTRACT_DEFAULT = re.compile(
    r"\bcontract_type\w*\s*(?::\s*\w[\w\[\] |]*)?=\s*[\"'](?:fixed|tm|other)[\"']"
    r"|\"contract_type\"\s*:\s*\"(?:fixed|tm|other)\""
    r"|default_contract\w*\s*=\s*[\"']",
    re.IGNORECASE,
)
# Prompt examples: no amount, rate, count, rating, date, month, currency or country to copy.
PROMPT_NUMBER = re.compile(
    r"\"(?:amount|day_rate|rate|price|cost|total|engineers|weeks|rating|days)\"\s*:\s*-?\d"
)
PROMPT_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
MONTHS = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|"
    r"December)\b"
)
MONEY = re.compile(r"[$€£]\s?\d|\b\d[\d,.]*\s?(?:USD|EUR|GBP)\b|\"(?:USD|EUR|GBP)\"")
PROMPT_COUNTRY = re.compile(rf"\b(?:{COUNTRY_WORDS})\b")


def scanned_files() -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    return [
        f
        for f in listed
        if f.endswith(SCANNED_SUFFIXES)
        and not f.startswith(NOT_SCANNED)
        and f not in ("README.md", ".env.example")
    ]


def lines_of(path: str) -> list[tuple[int, str]]:
    text = (ROOT / path).read_text(encoding="utf-8", errors="replace")
    return list(enumerate(text.splitlines(), start=1))


def allowed(table: dict[tuple[str, str], str], path: str, line: str) -> bool:
    return any(
        (path == where or (where.endswith("/") and path.startswith(where))) and marker in line
        for where, marker in table
    )


def test_the_scan_covers_the_app() -> None:
    files = scanned_files()
    for expected in (
        "config.py",
        "static/index.html",
        "static/js/app.js",
        "agents/prompts/business_analyst.md",
    ):
        assert expected in files
    assert not [f for f in files if f.startswith(("tests/", "docs/"))]


def test_no_sample_client_or_country_as_a_value() -> None:
    hits = [
        f"{path}:{n}: {line.strip()}"
        for path in scanned_files()
        for n, line in lines_of(path)
        if any(name in line for name in SAMPLE_NAMES) and not allowed(SAMPLE_ALLOWED, path, line)
    ]
    assert hits == [], "\n".join(hits)


def test_no_country_as_a_default() -> None:
    hits = [
        f"{path}:{n}: {line.strip()}"
        for path in scanned_files()
        for n, line in lines_of(path)
        if COUNTRY_DEFAULT.search(line)
    ]
    assert hits == [], "\n".join(hits)


def test_no_contract_type_as_a_default() -> None:
    hits = [
        f"{path}:{n}: {line.strip()}"
        for path in scanned_files()
        for n, line in lines_of(path)
        if CONTRACT_DEFAULT.search(line)
    ]
    assert hits == [], "\n".join(hits)


def test_the_firm_is_named_only_where_it_is_meant_to_be() -> None:
    hits = [
        f"{path}:{n}: {line.strip()}"
        for path in scanned_files()
        for n, line in lines_of(path)
        if config.FIRM_NAME in line and not allowed(FIRM_ALLOWED, path, line)
    ]
    assert hits == [], "\n".join(hits)


def test_prompt_examples_hold_nothing_a_model_could_copy() -> None:
    prompts = sorted((ROOT / "agents" / "prompts").glob("*.md"))
    assert prompts
    hits = []
    for prompt in prompts:
        for n, line in enumerate(prompt.read_text(encoding="utf-8").splitlines(), start=1):
            for what, pattern in (
                ("number", PROMPT_NUMBER),
                ("date", PROMPT_DATE),
                ("month", MONTHS),
                ("money", MONEY),
                ("country", PROMPT_COUNTRY),
            ):
                if pattern.search(line):
                    hits.append(f"{prompt.name}:{n}: {what}: {line.strip()[:120]}")
    assert hits == [], "\n".join(hits)


def test_the_patterns_catch_what_they_are_for() -> None:
    """The audit is not empty: each pattern flags the kind of line it exists to catch."""
    assert COUNTRY_DEFAULT.search("<option selected>Germany</option>")
    assert COUNTRY_DEFAULT.search('country = "United States"')
    assert COUNTRY_DEFAULT.search('value = form.get("country", "Germany")')
    assert COUNTRY_DEFAULT.search('const c = field.value or "France"')
    assert not COUNTRY_DEFAULT.search('"Germany": "DE",')  # the country list itself
    assert CONTRACT_DEFAULT.search('contract_type = "tm"')
    assert CONTRACT_DEFAULT.search('{"flags": {"contract_type": "fixed"}}')
    assert not CONTRACT_DEFAULT.search('- contract_type: "fixed" (fixed price), "tm" (...)')
    assert PROMPT_NUMBER.search('{"rate": {"amount": 600, "currency": "USD"}}')
    assert PROMPT_NUMBER.search('{"ratings": [{"rating": 7}]}')
    assert not PROMPT_NUMBER.search('{"phases": [{"no": 1, "engineers": <number>}]}')
    assert MONTHS.search('for example "the last week of February"')
    assert MONEY.search("a rate of $600 a day")
    assert PROMPT_DATE.search('"start": "2027-01-11"')
    assert PROMPT_COUNTRY.search("a client in Germany")


# --- Recorded samples (Phase 8b): everything about a sample comes from data/samples/index.json.

SAMPLE_CODE = (
    "services/sample.py",
    "routers/sample.py",
    "schemas/samples.py",
    "static/js/sample-runs.js",
    "static/js/app.js",
    "scripts/record_sample.py",
    "scripts/smoke.py",
)


def indexed_samples() -> list[dict]:
    return json.loads(config.SAMPLES_INDEX.read_text(encoding="utf-8"))["samples"]


def test_no_sample_id_title_or_client_is_written_into_the_app() -> None:
    words = {w for s in indexed_samples() for w in (s["id"], s["title"], s["client"])}
    hits = [
        f"{path}:{n}: {line.strip()}"
        for path in scanned_files()
        for n, line in lines_of(path)
        for word in words
        if word in line and not allowed(SAMPLE_ALLOWED, path, line)
    ]
    assert hits == [], "\n".join(hits)


def test_the_sample_code_special_cases_no_country() -> None:
    countries = {*config.COUNTRIES, *(s["country"] for s in indexed_samples() if s["country"])}
    pattern = re.compile(rf"\b(?:{'|'.join(re.escape(c) for c in countries)})\b")
    hits = [
        f"{path}:{n}: {line.strip()}"
        for path in SAMPLE_CODE
        for n, line in lines_of(path)
        if pattern.search(line)
    ]
    assert hits == [], "\n".join(hits)
