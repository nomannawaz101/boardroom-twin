"""Requirements from the brief (case file) and which proposal statements cover them.

The Business Analyst lists the requirements with an exact quote; code drops any whose quote is
not in the brief and numbers the rest R1, R2, ... The Proposal Manager tags each statement with
the requirement ids it covers. Code checks the cover; a requirement nothing covers is a gap,
shown as one, never hidden.
"""

import re
from collections.abc import Sequence
from typing import Protocol

import config
from domain.claims import normalize_text, statement_text, stems
from schemas.case_file import FLAG_NAMES, BoardFlags, CaseFile, Requirement
from schemas.claims import Claim

REQUIREMENT_PREFIX = "R"
# Words that pin a busy period to a time: a month, a week or day, a season or a number.
DATE_TERMS = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b"
    r"|\b(?:week|weekend|month|quarter|year[- ]end|day|monday|tuesday|wednesday|thursday"
    r"|friday|saturday|sunday)s?\b|\b(?:winter|spring|summer|autumn|fall|christmas|holiday"
    r"|holidays|easter)\b|\d",
    re.IGNORECASE,
)
PEAK_TEXT = "Plan the work around the busy period: {peak}"


class Covering(Protocol):
    covers: list[str]


SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def near(first: str, second: str) -> re.Pattern[str]:
    """Either phrase within config.BILLING_PHRASE_WINDOW characters of the other."""
    gap = rf".{{0,{config.BILLING_PHRASE_WINDOW}}}?"
    return re.compile(rf"(?:{first}){gap}(?:{second})|(?:{second}){gap}(?:{first})", re.I | re.S)


TM_TERMS = r"time[- ]and[- ]materials|\bt&m\b"
FIXED_TERMS = r"fixed[- ]price|fixed fee"
TM_BILLING = near(r"\bbilled\b|\bbilling\b|\bpriced\b", TM_TERMS)
FIXED_BILLING = near(FIXED_TERMS, r"\bbilled\b|\bpriced\b|\bcontract\b")


def contract_type_from_brief(brief: str) -> str | None:
    """The contract type a billing phrase in the brief states, or None. Used only when the
    Business Analyst left it unclear; both kinds stated stays unclear."""
    tm = TM_BILLING.search(brief) is not None
    fixed = FIXED_BILLING.search(brief) is not None
    if tm == fixed:
        return None
    return "tm" if tm else "fixed"


def plain(text: str) -> str:
    return " ".join(text.lower().split())


def missing_cues(brief: str, requirements: list[Requirement]) -> list[str]:
    """Cue phrases (config.REQUIREMENT_CUES) the brief uses where no requirement quotes the
    sentence the cue is in."""
    quotes = [plain(r.quote) for r in requirements if r.quote.strip()]
    missing = []
    for cue in config.REQUIREMENT_CUES:
        areas = [plain(s) for s in SENTENCE_END.split(brief) if cue in plain(s)]
        if not areas:
            continue
        if not any(q in area or area in q for area in areas for q in quotes):
            missing.append(cue)
    return missing


def thin_problems(requirements: list[Requirement], flags: BoardFlags, brief: str) -> list[str]:
    """What makes a Business Analyst answer thin, in words for the one retry."""
    problems = []
    if len(requirements) < config.MIN_REQUIREMENTS:
        problems.append(
            f"Only {len(requirements)} requirements had an exact quote from the brief; list "
            f"every requirement the brief states (at least {config.MIN_REQUIREMENTS})."
        )
    if all(getattr(flags, name) is None for name in FLAG_NAMES):
        problems.append("Every flag is unclear; set each flag the brief states facts for.")
    problems += [
        f"The brief mentions {cue}; list it as a requirement with its exact quote"
        for cue in missing_cues(brief, requirements)
    ]
    return problems


def merged_case_file(first: CaseFile, second: CaseFile) -> CaseFile:
    """Two answers for one brief, combined by code: requirements and systems from both (each
    quote or name once, the second answer's first since it was asked for what the first
    missed, within the caps), each flag from the first answer that is not unclear, and the
    richer goals, warnings and peak."""

    def by_key(items: list, key) -> list:  # noqa: ANN001 - requirements or systems
        seen, out = set(), []
        for item in items:
            k = key(item)
            if k not in seen:
                seen.add(k)
                out.append(item)
        return out

    flags = {
        name: getattr(first.flags, name)
        if getattr(first.flags, name) is not None
        else getattr(second.flags, name)
        for name in FLAG_NAMES
    }
    return first.model_copy(
        update={
            "requirements": by_key(
                [*second.requirements, *first.requirements], lambda r: plain(r.quote)
            )[: config.MAX_REQUIREMENTS],
            "systems": by_key([*second.systems, *first.systems], lambda s: plain(s.name))[
                : config.LIST_CAP_MEDIUM
            ],
            "flags": BoardFlags.model_validate(flags),
            "goals": first.goals if len(first.goals) >= len(second.goals) else second.goals,
            "warnings": first.warnings
            if len(first.warnings) >= len(second.warnings)
            else second.warnings,
            "peak": first.peak or second.peak,
            "peak_quote": first.peak_quote or second.peak_quote,
            "rate": first.rate or second.rate,
            "team": first.team or second.team,
            "start": first.start or second.start,
        }
    )


def dated(text: str | None) -> bool:
    return bool(text) and DATE_TERMS.search(text or "") is not None


def checked_peak(
    peak: str | None, quote: str | None, quote_in_brief: bool
) -> tuple[str | None, str | None]:
    """The peak as a date-bearing phrase with its exact quote. A peak without any date word
    takes its quote when that is in the brief and names a time; otherwise there is no peak."""
    quote = quote if quote and quote_in_brief else None
    if dated(peak):
        return peak, quote
    if quote and dated(quote):
        return quote, quote
    return None, None


def with_peak(
    requirements: list[Requirement], peak: str | None, quote: str | None
) -> list[Requirement]:
    """The peak is also a requirement (a risk the proposal must address), unless a listed
    requirement already quotes the same words."""
    if not peak or not quote:
        return requirements
    if any(
        quote.lower() in r.quote.lower() or r.quote.lower() in quote.lower() for r in requirements
    ):
        return requirements
    peak_requirement = Requirement(text=PEAK_TEXT.format(peak=peak), kind="risk", quote=quote)
    return [*requirements[: config.MAX_REQUIREMENTS - 1], peak_requirement]  # still within the cap


def numbered(requirements: list[Requirement]) -> list[Requirement]:
    """The requirements that passed the quote check, numbered R1, R2, ... in order."""
    return [
        r.model_copy(update={"id": f"{REQUIREMENT_PREFIX}{i}"})
        for i, r in enumerate(requirements, 1)
    ]


def requirement_words(text: str) -> set[str]:
    return {w for w in normalize_text(text).split() if w not in config.DUPLICATE_STOPWORDS}


def overlap(first: str, second: str) -> float:
    one, two = requirement_words(first), requirement_words(second)
    return len(one & two) / len(one | two) if one and two else 0.0


def same_requirement(first: Requirement, second: Requirement) -> bool:
    """The same requirement listed twice: the same quote, or text or quote whose word sets
    overlap by at least config.NEAR_DUPLICATE_SIMILARITY (shared words over all words)."""
    if normalize_text(first.quote) == normalize_text(second.quote):
        return True
    limit = config.NEAR_DUPLICATE_SIMILARITY
    return overlap(first.text, second.text) >= limit or overlap(first.quote, second.quote) >= limit


def distinct(requirements: list[Requirement]) -> tuple[list[Requirement], dict[str, str]]:
    """Each requirement once, the first listing kept, and which id each repeat stands for."""
    kept: list[Requirement] = []
    alias: dict[str, str] = {}
    for requirement in requirements:
        first = next((k for k in kept if same_requirement(k, requirement)), None)
        if first is None:
            kept.append(requirement)
        elif requirement.id and first.id:
            alias[requirement.id] = first.id
    return kept, alias


def covered_ids(statements: Sequence[Covering]) -> set[str]:
    return {rid for s in statements for rid in s.covers}


def requirement_gaps(
    requirements: list[Requirement], statements: Sequence[Covering]
) -> list[Requirement]:
    """Requirements no statement covers, in order, each once: a statement that covers a
    repeat covers the requirement it repeats."""
    kept, alias = distinct(requirements)
    covered = {alias.get(rid, rid) for rid in covered_ids(statements)}
    return [r for r in kept if r.id not in covered]


class Tagged(Covering, Protocol):
    origin: str
    section: str
    text: str


def shown_as_assumption(statement: Tagged) -> bool:
    """TO CONFIRM as the screens will show it: code tags anything in Assumptions, or starting
    "Confirm with the client:", as an assumption, whatever origin the model gave."""
    asks = statement.text.strip().lower().startswith("confirm with the client")
    return statement.origin == "assumption" or statement.section == "assumptions" or asks


ASSUMED_CONSTRAINT = (
    'covered only by a "Confirm with the client" assumption, but the brief states it: write '
    "it as our commitment in scope, risks or next_steps"
)


def assumed_constraints(
    requirements: list[Requirement], statements: Sequence[Tagged]
) -> list[Requirement]:
    """Constraints the client stated (data stays in the EU, named production access, a
    handover runbook) that only a TO CONFIRM assumption covers. A stated constraint is a
    commitment; only unknowns are assumptions."""
    kept, alias = distinct(requirements)
    covering: dict[str, list[bool]] = {}
    for statement in statements:
        for rid in statement.covers:
            covering.setdefault(alias.get(rid, rid), []).append(shown_as_assumption(statement))
    return [
        r for r in kept if r.kind == "constraint" and covering.get(r.id) and all(covering[r.id])
    ]


def restated_requirement(text: str, requirements: list[Requirement]) -> Requirement | None:
    """The brief requirement a statement only restates: the same words, or word stems that
    overlap by at least config.NEAR_DUPLICATE_SIMILARITY."""
    body = statement_text(text, False)
    words = stems(body)
    for requirement in requirements:
        if normalize_text(body) == normalize_text(requirement.text):
            return requirement
        other = stems(requirement.text) | stems(requirement.quote)
        if words and len(words & other) / len(words | stems(requirement.text)) >= (
            config.NEAR_DUPLICATE_SIMILARITY
        ):
            return requirement
    return None


PROMISE_ORIGINS = ("proposal", "derived", "architect")


def committed_constraints(claims: list[Claim], requirements: list[Requirement]) -> list[Claim]:
    """A statement that covers a constraint the client stated, and is neither the client's own
    words (FROM BRIEF) nor TO CONFIRM, is our promise: OUR COMMITMENT, checked before sending."""
    constraints = {r.id for r in requirements if r.kind == "constraint"}
    tagged = []
    for claim in claims:
        if not claim.locked and claim.origin in PROMISE_ORIGINS and constraints & set(claim.covers):
            claim = claim.model_copy(update={"origin": "commitment", "quote": None})
        tagged.append(claim)
    return tagged


def coverage_line(requirements: list[Requirement], statements: Sequence[Covering]) -> str:
    """The coverage of the distinct requirements extracted, such as "7 of 8 extracted
    requirements covered"; empty when the brief listed none. Never a claim about the whole brief."""
    kept, _ = distinct(requirements)
    if not kept:
        return ""
    covered = len(kept) - len(requirement_gaps(requirements, statements))
    return f"{covered} of {len(kept)} extracted requirements covered"


# --- Completeness: how many requirements a brief states, and reading a long brief in parts ---

OBLIGATION = re.compile(
    r"\b(?:must|shall|should|will|needs?|need to|requires?|required|support|supports|provide|"
    r"provides|ensure|ensures|prevent|prevents|detect|detects|enforce|enforces|maintain|"
    r"maintains|manage|manages|include|includes)\b",
    re.IGNORECASE,
)
LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+\S")
HEADING = re.compile(r"^\s*(?:#{1,6}\s+\S|\d+(?:\.\d+)*\.?\s+[A-Z][^.!?]{0,80}$)")
MUST_STYLE = re.compile(r"\b(?:must|shall|required|requires?|mandatory|need to|needs to)\b", re.I)


def requirement_candidates(brief: str) -> int:
    """Sentences and list items that state a requirement, counted by code: an obligation word
    (must, shall, should, need, support, provide, ensure ...) or a list item under a heading.
    A rough count, only to say plainly when the extracted list may be incomplete."""
    count = 0
    under_heading = False
    in_questions = False  # the brief's own list of open questions is not requirements
    for line in brief.splitlines():
        if not line.strip():
            continue
        if HEADING.match(line) and not LIST_ITEM.match(line):
            under_heading = True
            in_questions = QUESTIONS_HEADING.search(line) is not None
            continue
        if in_questions:
            continue
        if LIST_ITEM.match(line):
            item = LIST_ITEM_MARK.sub("", line)
            if not for_the_bidder(item):
                count += 1 if (under_heading or OBLIGATION.search(line)) else 0
            continue
        count += sum(
            1
            for s in re.split(r"(?<=[.!?])\s+", line)
            if OBLIGATION.search(s) and not for_the_bidder(s)
        )
    return count


# What the brief asks the bidder to write in the proposal ("Explain ...", "Estimate ...") and
# questions are not requirements of the solution, so code does not count them.
BIDDER_VERBS = re.compile(
    r"^\s*(?:explain|propose|recommend|describe|provide|state|estimate|include|address|identify|"
    r"assess|demonstrate|define|separate|record)\b",
    re.IGNORECASE,
)
QUESTIONS_HEADING = re.compile(r"\bquestions?\b", re.IGNORECASE)
LIST_ITEM_MARK = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


def for_the_bidder(sentence: str) -> bool:
    """An instruction to the bidder or a question, not something the solution must do."""
    text = sentence.strip()
    return bool(BIDDER_VERBS.match(text)) or text.endswith("?")


def brief_sections(brief: str) -> list[str]:
    """The brief split at headings, else at blank lines."""
    sections: list[list[str]] = [[]]
    for line in brief.splitlines():
        if (
            HEADING.match(line)
            and not LIST_ITEM.match(line)
            and any(s.strip() for s in sections[-1])
        ):
            sections.append([])
        sections[-1].append(line)
    if len(sections) == 1:
        return [s for s in re.split(r"\n\s*\n", brief) if s.strip()]
    return ["\n".join(s).strip() for s in sections if any(x.strip() for x in s)]


def brief_chunks(brief: str, limit: int = config.CHUNK_CHARS) -> list[str]:
    """Parts of at most `limit` characters, whole sections together where they fit; a section
    longer than the limit is split at its lines."""
    pieces: list[str] = []
    for section in brief_sections(brief):
        if len(section) <= limit:
            pieces.append(section)
            continue
        current = ""
        for line in section.splitlines():
            while len(line) > limit:  # one very long line
                pieces.append(line[:limit])
                line = line[limit:]
            if current and len(current) + 1 + len(line) > limit:
                pieces.append(current)
                current = ""
            current = f"{current}\n{line}" if current else line
        if current:
            pieces.append(current)
    chunks: list[str] = []
    for piece in pieces:
        if chunks and len(chunks[-1]) + 2 + len(piece) <= limit:
            chunks[-1] = f"{chunks[-1]}\n\n{piece}"
        else:
            chunks.append(piece)
    return chunks


def must_first(requirements: list[Requirement]) -> list[Requirement]:
    """Must-style requirements (must, shall, required) first; each group keeps its order."""
    musts = [r for r in requirements if MUST_STYLE.search(f"{r.quote} {r.text}")]
    rest = [r for r in requirements if r not in musts]
    return [*musts, *rest]


def coverage_note(extracted: int, candidates: int) -> str:
    """A plain line when the extracted list looks short against the brief's own count."""
    if candidates and extracted < config.REQUIREMENT_SHARE * candidates:
        return (
            "The brief may contain more requirements: about "
            f"{candidates} requirement sentences were found."
        )
    return ""
