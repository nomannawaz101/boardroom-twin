"""The Brief check: fixed rules, no model, run after draft 1 and after each revision. It checks
the draft against the brief's own facts and removes a client name that leaked in from another
brief. Pure code.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

import config
from domain.brief_facts import (
    THE_CLIENT,
    contains_words,
    country_conflict,
    detect_country,
    find_listed,
)
from domain.claims import BASIS_TERMS, UNSTATED_BASIS
from domain.duration import (
    comparison_text,
    from_case_file,
    plan_differs,
    planned_working_days,
)
from domain.requirements import coverage_note, distinct
from domain.risks import allowed_rules
from schemas.case_file import CaseFile, stated_contract_type
from schemas.claims import Claim
from schemas.cost import CostEstimate
from schemas.revision import BriefCheck
from schemas.timeline import Schedule

REGULATION_NAMES = sorted(
    {n for names in config.REGULATIONS.values() for n in names}, key=len, reverse=True
)


@dataclass(frozen=True)
class Checked:
    claims: list[Claim]
    checks: list[BriefCheck]
    removed: list[str]  # plain lines for "Check before sending": what the check changed


def leaked_names(case_file: CaseFile, brief: str) -> list[str]:
    """Sample clients' names that are neither this run's client nor in the brief."""
    own = case_file.client.lower()
    return [n for n in config.SAMPLE_CLIENTS if n.lower() != own and not contains_words(brief, n)]


def without_leaked_names(
    claims: list[Claim], case_file: CaseFile, brief: str
) -> tuple[list[Claim], list[str]]:
    """A foreign client's name in a statement is replaced by this client's name (or "the
    client"); a statement that is only that name is dropped. Each change is reported."""
    names = leaked_names(case_file, brief)
    client = case_file.client or THE_CLIENT
    kept: list[Claim] = []
    removed: list[str] = []
    for claim in claims:
        text = claim.text
        for name in names:
            if contains_words(text, name):
                text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", client, text, flags=re.IGNORECASE)
                removed.append(
                    f"A statement named {name}, which is not in the brief; it now says {client}."
                )
        if text.strip(" .") == client:
            continue
        kept.append(claim if text == claim.text else claim.model_copy(update={"text": text}))
    return kept, removed


def statements_text(claims: Sequence[Claim]) -> str:
    return "\n".join(c.text for c in claims)


def plain(text: str) -> str:
    """Lower case, accents removed, punctuation as spaces: "Valdoré, S.A." reads
    "valdore s a"."""
    decomposed = unicodedata.normalize("NFKD", text)
    letters = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w]+|_", " ", letters).split())


def names_client(text: str, client: str) -> bool:
    """The client's name in the text as whole words, ignoring accents, case and punctuation."""
    name = plain(client)
    return bool(name) and f" {name} " in f" {plain(text)} "


def client_check(claims: Sequence[Claim], case_file: CaseFile) -> BriefCheck:
    client = case_file.client or THE_CLIENT
    named = names_client(statements_text(claims), client)
    if named:
        return BriefCheck(
            name="client", passed=True, text=f"The draft names the client as {client}."
        )
    return BriefCheck(
        name="client", passed=False, text=f"No statement names the client ({client})."
    )


def foreign_client_check(removed: list[str]) -> BriefCheck:
    if not removed:
        return BriefCheck(name="foreign_client", passed=True, text="No other client is named.")
    return BriefCheck(
        name="foreign_client",
        passed=False,
        text="Another client's name was in the draft; code replaced it.",
    )


def country_check(claims: Sequence[Claim], case_file: CaseFile) -> BriefCheck:
    text = statements_text(claims)
    own = case_file.country
    others = sorted({name for _, name in find_listed(text) if name != own})
    code = config.COUNTRIES.get(own, "")
    allowed = set(allowed_rules(code))
    rules = [r for r in REGULATION_NAMES if contains_words(text, r)]
    wrong_rules = [r for r in rules if r not in allowed and not any(r in a for a in allowed)]
    problems = []
    if others:
        problems.append(f"names {', '.join(others)}")
    if wrong_rules:
        problems.append(f"names {', '.join(wrong_rules)}")
    where = own or "an unnamed country"
    if problems:
        return BriefCheck(
            name="country",
            passed=False,
            text=f"The draft {' and '.join(problems)}, but the client is in {where}.",
        )
    return BriefCheck(name="country", passed=True, text=f"Country and data rules match {where}.")


def country_choice_check(case_file: CaseFile, brief: str) -> BriefCheck | None:
    """The user chose a country and the brief names another: the choice stands, and this line
    says so (amber, also in "Check before sending"). Nothing when the form said "Detect"."""
    if case_file.country_source != "form" or not case_file.country:
        return None
    named = case_file.brief_country or detect_country(brief)
    if not named or named == case_file.country:
        return None
    return BriefCheck(
        name="country_choice", passed=False, text=country_conflict(case_file.country, named)
    )


def duration_check(
    case_file: CaseFile,
    schedule: Schedule | None,
    estimate: CostEstimate | None,
    claims: Sequence[Claim] = (),
) -> BriefCheck:
    stated = from_case_file(case_file)
    if stated is None:
        return BriefCheck(name="duration", passed=True, text="The brief states no duration.")
    planned = planned_working_days(schedule, estimate, claims)
    if planned <= 0:
        text = "There is no plan length to compare with the brief's yet."
        return BriefCheck(name="duration", passed=True, text=text)
    # Inside the stated range, or within 25 percent of it, passes.
    return BriefCheck(
        name="duration",
        passed=not plan_differs(planned, stated),
        text=comparison_text(stated, planned),
    )


def basis_check(claims: Sequence[Claim], case_file: CaseFile) -> BriefCheck:
    contract = stated_contract_type(case_file.flags.contract_type if case_file.flags else None)
    if contract:
        return BriefCheck(
            name="commercial_basis", passed=True, text="The commercial basis is the brief's."
        )
    named = [
        c
        for c in claims
        if BASIS_TERMS.search(c.text) and UNSTATED_BASIS not in c.text and not c.locked
    ]
    if named:
        return BriefCheck(
            name="commercial_basis",
            passed=False,
            text="The draft names a commercial basis the brief does not state.",
        )
    return BriefCheck(
        name="commercial_basis",
        passed=True,
        text="No commercial basis is stated; the client is asked to confirm it.",
    )


def requirements_check(case_file: CaseFile) -> BriefCheck:
    extracted = len(distinct(case_file.requirements)[0])
    note = coverage_note(extracted, case_file.requirement_candidates)
    if note:
        return BriefCheck(name="requirements", passed=False, text=note)
    return BriefCheck(
        name="requirements",
        passed=True,
        text=f"{extracted} requirements extracted from the brief.",
    )


def brief_check(
    claims: list[Claim],
    case_file: CaseFile,
    brief: str,
    schedule: Schedule | None,
    estimate: CostEstimate | None,
) -> Checked:
    """Every check, in a fixed order. Only a leaked client name changes the statements."""
    fixed, removed = without_leaked_names(claims, case_file, brief)
    checks = [
        client_check(fixed, case_file),
        foreign_client_check(removed),
        country_check(fixed, case_file),
        *([choice] if (choice := country_choice_check(case_file, brief)) else []),
        duration_check(case_file, schedule, estimate, fixed),
        basis_check(fixed, case_file),
        requirements_check(case_file),
    ]
    return Checked(fixed, checks, removed)
