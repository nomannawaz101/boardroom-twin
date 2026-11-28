"""Code checks on the Solution Architect's design: real system names and no invented read-only."""

import config
from domain.claims import fill_empty_sections, says_read_only
from schemas.answers import SolutionArchitectAnswer
from schemas.case_file import NamedSystem
from schemas.claims import Claim


def is_generic(name: str) -> bool:
    return name.strip().lower() in config.GENERIC_SYSTEM_NAMES


def names_a_system(name: str, systems: list[NamedSystem]) -> bool:
    wanted = name.strip().lower()
    return any(s.name.lower() in wanted or wanted in s.name.lower() for s in systems)


def checked_design(
    design: SolutionArchitectAnswer, systems: list[NamedSystem], brief: str
) -> SolutionArchitectAnswer:
    """Integrations keep only the systems the brief names (never a generic "Existing Systems"),
    and read_only stays unset unless the brief says read-only."""
    keep_read_only = says_read_only(brief)
    integrations = []
    for integration in design.integrations:
        if is_generic(integration.system):
            continue
        if systems and not names_a_system(integration.system, systems):
            continue
        read_only = integration.read_only if keep_read_only else None
        integrations.append(integration.model_copy(update={"read_only": read_only}))
    return design.model_copy(update={"integrations": integrations})


def without_unsupported_read_only(claims: list[Claim], brief: str) -> list[Claim]:
    """No statement says "read-only" unless the brief does; such a statement is left out and an
    emptied section gets its TO CONFIRM line back."""
    if says_read_only(brief):
        return claims
    kept = [c for c in claims if c.locked or not says_read_only(c.text)]
    return fill_empty_sections(kept) if len(kept) != len(claims) else claims
