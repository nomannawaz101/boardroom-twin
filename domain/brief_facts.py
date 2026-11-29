"""The client's name and country, decided by code from the form, the brief and the analyst's
answer. Pure code. A name or a country is used only when the user typed or chose it, or the
brief itself contains it; nothing is ever defaulted.
"""

import re
from dataclasses import dataclass
from typing import Literal

import config

Source = Literal["form", "brief", "assumed"]

THE_CLIENT = "the client"
OTHER_COUNTRY = "other"  # the form's "Other (named in the brief)"
LABEL_WINDOW = 2_000  # a labelled client line is looked for near the start of the brief
LABEL = re.compile(
    r"^[ \t#*>\-]*(?:client|customer|company|organisation|organization)(?:\s+name)?"
    r"\s*[:\-–]?\s+(?P<name>[^\n]{2,120}?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
FICTIONAL = re.compile(
    r"[\s,;\-–(]*\b(?:fictional|fictitious|made[- ]up)\b\)?[.\s]*$", re.IGNORECASE
)
NAME_JOINERS = {"of", "and", "&", "the", "for", "de", "la", "du", "von", "van"}
NAME_SUFFIXES = {"inc", "ltd", "llc", "plc", "gmbh", "ag", "sa", "bv", "co", "corp", "limited"}
MAX_NAME_WORDS = 8


@dataclass(frozen=True)
class Fact:
    value: str
    source: Source
    note: str = ""  # a plain line for flags.assumed, when the value was not simply given
    code: str = ""  # for a country: its code in config.COUNTRIES, else "" (not supported)


def words_of(text: str) -> list[str]:
    return re.findall(r"[\w&'.-]+", text)


def contains_words(text: str, phrase: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE) is not None


# --- Client ---


def main_words(name: str) -> list[str]:
    return [
        w.strip(".'")
        for w in words_of(name)
        if len(w.strip(".'")) >= 3
        and w.lower().strip(".") not in NAME_SUFFIXES
        and w.lower() not in NAME_JOINERS
    ]


def named_in_brief(name: str, brief: str) -> bool:
    """Every main word of the name appears in the brief as a word."""
    found = main_words(name)
    return bool(found) and all(contains_words(brief, w) for w in found)


def looks_like_a_name(text: str) -> bool:
    found = words_of(text)
    if not found or len(found) > MAX_NAME_WORDS:
        return False
    return all(w[0].isupper() or w[0].isdigit() or w.lower() in NAME_JOINERS for w in found)


def labelled_client(brief: str) -> str:
    """A labelled line near the start ("Client: X", "Client X Fictional"), else ""."""
    for match in LABEL.finditer(brief[:LABEL_WINDOW]):
        name = FICTIONAL.sub("", match.group("name")).strip(" .,:;-–")
        if name and looks_like_a_name(name):
            return name
    return ""


def is_stale_client(given: str, brief: str) -> bool:
    """A sample's client left on the form while the brief is about someone else."""
    return given.lower() in {c.lower() for c in config.SAMPLE_CLIENTS} and not contains_words(
        brief, given
    )


def resolve_client(given: str, answered: str, brief: str) -> Fact:
    notes = []
    if given and not is_stale_client(given, brief):
        return Fact(given, "form")
    if given:
        notes.append(
            f"The client name on the form ({given}) is not in the brief, so it was not used."
        )
    if answered and named_in_brief(answered, brief):
        return Fact(answered.strip(), "brief", " ".join(notes))
    labelled = labelled_client(brief)
    if labelled:
        return Fact(labelled, "brief", " ".join(notes))
    notes.append('The brief does not name the client, so the proposal says "the client".')
    return Fact(THE_CLIENT, "assumed", " ".join(notes))


# --- Country ---


def alias_table() -> dict[str, str]:
    table = {name: name for name in config.COUNTRIES}
    table.update(config.COUNTRY_ALIASES)
    return table


def find_listed(text: str) -> list[tuple[int, str]]:
    """Listed countries the text names (by name or alias), with where they first appear. Short
    all-capital aliases (US, UK, UAE) must be written in capitals."""
    found: dict[str, int] = {}
    for alias, name in alias_table().items():
        flags = 0 if alias.replace(".", "").isupper() and len(alias) <= 4 else re.IGNORECASE
        match = re.search(rf"(?<![\w.]){re.escape(alias)}(?![\w])", text, flags)
        if match and (name not in found or match.start() < found[name]):
            found[name] = match.start()
    return sorted((at, name) for name, at in found.items())


def listed_name(text: str) -> str:
    """The listed country a single country text stands for (a name or an alias), else ""."""
    hits = find_listed(text.strip())
    return hits[0][1] if hits and len(text.strip()) <= 40 else ""


def is_stale_country(given: str, brief: str) -> bool:
    return given in config.SAMPLE_COUNTRIES and given not in {n for _, n in find_listed(brief)}


def resolve_country(given: str, answered: str, brief: str) -> Fact:
    notes = []
    if given in config.COUNTRIES and not is_stale_country(given, brief):
        return Fact(given, "form", code=config.COUNTRIES[given])
    if given in config.COUNTRIES:
        notes.append(f"The country on the form ({given}) is not in the brief, so it was not used.")
    named = [name for _, name in find_listed(brief)]
    answered_listed = listed_name(answered) if answered else ""
    if named:
        pick = answered_listed if answered_listed in named else named[0]
        return Fact(pick, "brief", " ".join(notes), config.COUNTRIES[pick])
    if answered and contains_words(brief, answered.strip()):
        # A country the brief names that is not on the supported list: shown as written, with no
        # regulation names and the holidays library's holidays only.
        return Fact(answered.strip(), "brief", " ".join(notes))
    notes.append(
        "The brief does not name the client's country, so public holidays and local data rules "
        "were not checked."
    )
    return Fact("", "assumed", " ".join(notes))


def holiday_library_code(country: str) -> str:
    """The holidays library's code for a country outside the form's list, else "" (unknown)."""
    if not country:
        return ""
    import holidays.registry  # the pure-Python holidays library, already a dependency

    wanted = re.sub(r"[^a-z]", "", country.lower())
    for key, entry in holidays.registry.COUNTRIES.items():
        if re.sub(r"[^a-z]", "", key) == wanted:
            return str(entry[1])
    return ""


# --- The country the brief names, whatever the form says (code only) ---

# Country names that are also everyday words or US states, never read as a country alone.
AMBIGUOUS_COUNTRIES = {"Georgia", "Jersey", "Chad", "Jordan", "Turkey", "Guinea", "Niger", "Mali"}
NEEDS_THE = {"United States", "United Kingdom", "United Arab Emirates", "Netherlands"}


def other_countries(text: str) -> list[tuple[int, str]]:
    """Countries outside the form's list that the text names (written with capitals), with
    where they first appear, from the holidays library's country names."""
    import holidays.registry

    listed = set(config.COUNTRIES)
    found: list[tuple[int, str]] = []
    for key in holidays.registry.COUNTRIES:
        name = " ".join(part.capitalize() for part in key.split("_"))
        if name in listed or name in AMBIGUOUS_COUNTRIES or len(name) < 4:
            continue
        match = re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text)
        if match:
            found.append((match.start(), name))
    return sorted(found)


def detect_country(text: str) -> str:
    """The first country the text names: a listed one (by name or alias) or any other. "" when
    it names none."""
    hits = [*find_listed(text), *other_countries(text)]
    return min(hits)[1] if hits else ""


def with_the(country: str) -> str:
    return f"the {country}" if country in NEEDS_THE else country


def country_conflict(chosen: str, named: str) -> str:
    """ "You chose Pakistan. The brief names the United States." """
    return f"You chose {chosen}. The brief names {with_the(named)}."
