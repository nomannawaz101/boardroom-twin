"""Claims: code assigns ids, builds the calculated claims and keeps them locked.

A model can never edit a calculated claim; every rebuild recreates them from the numbers.
"""

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Literal, get_args

import config
from domain.cost import stage_days
from schemas.answers import Change
from schemas.claims import ASSUMPTION_PREFIX, Claim, DraftClaim, Section
from schemas.cost import CostEstimate, PhaseEffort
from schemas.timeline import Schedule

CLAIM_PREFIX = "C"
# The on-screen tags (plan section 7.2). Recommendations carry no tag.
ORIGIN_TAGS: dict[str, str] = {
    "brief": "FROM BRIEF",
    "calculated": "CALCULATED",
    "assumption": "TO CONFIRM",
    "commitment": "OUR COMMITMENT",
}
COMMITMENT = re.compile("|".join(re.escape(p) for p in config.COMMITMENT_PHRASES), re.IGNORECASE)
# Origins a promise of our own terms can be re-tagged from: never the client's facts or code's.
PROMISE_ORIGINS = ("proposal", "derived", "architect")
COST_SECTION: Section = "team_cost"
TIMELINE_SECTION: Section = "timeline"
DEFAULT_ADD_SECTION: Section = "proposed_solution"
PROTECTED_ORIGINS = ("brief", "calculated")
PROTECTED_SECTIONS: tuple[Section, ...] = ("team_cost", "timeline")
NOT_WORD_OR_SPACE = re.compile(r"[^\w\s]")
# A sentence that sets a commercial fact: the contract type or a cap, a rate or price, an
# amount of money, a number of people or of days, weeks or months, or a calendar date. Words
# such as "cost" or "engineer-days" alone are fine: "a change request states the effect on
# engineer-days and cost" is our own term, not a new figure.
NUMBER_WORD = r"(?:\d[\d,.]*|one|two|three|four|five|six|seven|eight|nine|ten|twelve)"
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
COMMERCIAL_FACT = re.compile(
    r"fixed[- ]price|time[- ]and[- ]materials|\bt&m\b|not[- ]to[- ]exceed|\bcap(?:ped)?\b"
    r"|\bceiling\b|\bdiscount|\bfirm price\b|\bcontract type\b"
    r"|\b(?:day|daily|hourly)\s+rates?\b|\brates?\s+(?:of|to|at|drops?|falls?)\b"
    r"|\bper\s+(?:engineer-)?(?:day|hour)\b"
    r"|\b(?:lower|reduced?|new|total)\s+(?:price|cost|fee)\b"
    r"|[$€£]\s?\d|\b\d[\d,.]*\s?(?:usd|eur|gbp|k)\b"
    rf"|\b{NUMBER_WORD}\s+(?:more\s+|extra\s+|additional\s+|fewer\s+)?"
    r"(?:engineers?|people|developers?|ftes?|weeks?|months?|days?|working days|engineer-days?)\b"
    rf"|\b{MONTH}\s+\d{{1,2}}\b|\b\d{{1,2}}\s+{MONTH}(?=\s|$|[,.])|\b{MONTH}\s+\d{{4}}\b"
    r"|\b\d{4}-\d{2}-\d{2}\b",
    re.IGNORECASE,
)
STATUS = re.compile("|".join(rf"\b{re.escape(p)}\b" for p in config.STATUS_PHRASES), re.IGNORECASE)
READ_ONLY = re.compile(r"\bread[- ]only\b", re.IGNORECASE)
PRICING = re.compile("|".join(re.escape(p) for p in config.PRICING_PHRASES), re.IGNORECASE)
CAP_TERMS = re.compile(r"\b(?:cap|capped|ceiling)\b|not[- ]to[- ]exceed", re.IGNORECASE)
CONTRACT_WORDS = {"fixed": "fixed price", "tm": "time and materials"}
COMMERCIAL_MODEL_TEXT = "The commercial model is {kind}."
UNKNOWN_MODEL = "the commercial model (fixed price or time and materials)."
# With no contract type in the case file, a statement that names a commercial basis is
# invented: it gives way to one line asking the client.
BASIS_TERMS = re.compile(
    r"\b(?:fixed[- ]price|fixed[- ]fee|time[- ]and[- ]materials|time & materials|T&M|capped|"
    r"cap|ceiling|retainer|commercial model|pricing model|commercial basis)\b|not[- ]to[- ]exceed",
    re.IGNORECASE,
)
UNSTATED_BASIS = "the commercial basis for the engagement"
MISSING_COST = "the day rate and team size, so the cost can be calculated."
MISSING_START = "the start date, so the dates can be calculated."
HOLIDAYS_NOT_CHECKED = "the dates count weekdays only; public holidays are not checked yet."
DURATION_TEXT = (
    "Duration: {weeks} ({days} working days) from the start date. Start date to confirm."
)
EFFORT_TEXT = "Effort: {engineer_days} engineer-days over {phases}. Cost to confirm: no day rate."
NOT_DRAFTED = "{section} is not drafted yet."
SECTION_TITLES: dict[Section, str] = {
    "executive_summary": "Executive summary",
    "client_situation": "Client situation",
    "proposed_solution": "Proposed solution",
    "scope": "Scope",
    "timeline": "Timeline and milestones",
    "team_cost": "Team and cost",
    "risks": "Risks and mitigations",
    "assumptions": "Assumptions",
    "next_steps": "Next steps",
}

RefusalReason = Literal[
    "locked", "unknown_claim", "protected", "duplicate", "decision", "status", "unsupported"
]
CalculatedText = tuple[Section, str]


@dataclass(frozen=True)
class ChangeOutcome:
    claims: list[Claim]
    refused: RefusalReason | None = None


def format_number(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.{config.MONEY_DECIMALS}f}"


def format_money(amount: float, currency: str) -> str:
    symbol = config.CURRENCY_SYMBOLS.get(currency)
    number = format_number(amount)
    return f"{symbol}{number}" if symbol else f"{number} {currency}"


def claim_number(claim_id: str) -> int:
    digits = claim_id.removeprefix(CLAIM_PREFIX)
    return int(digits) if digits.isdigit() else 0


def next_claim_id(claims: list[Claim]) -> str:
    return f"{CLAIM_PREFIX}{max((claim_number(c.id) for c in claims), default=0) + 1}"


def format_date(day: date) -> str:
    return f"{day:%a %b} {day.day}, {day.year}"


def cost_texts(estimate: CostEstimate) -> list[CalculatedText]:
    """One sentence per stage plus the total, all built from code-computed numbers. Our
    delivery phases are called stages in every text, because a client's own "second phase"
    means something else."""
    money = estimate.currency
    texts: list[CalculatedText] = [
        (
            COST_SECTION,
            f"Stage {p.no}: {p.engineers} engineers x {format_number(p.days)} days x "
            f"{format_money(p.rate, money)} = {format_money(p.cost, money)}.",
        )
        for p in estimate.phases
    ]
    total = (
        f"Total: {format_number(estimate.engineer_days)} engineer-days, "
        f"{format_money(estimate.total, money)}."
    )
    texts.append((COST_SECTION, total))
    if estimate.reference is not None:
        texts.append((COST_SECTION, reference_text(estimate)))
    return texts


REFERENCE_TEXT = (
    "For reference: {total} is about {amount} {currency} at the {date} rate of {rate} ({source})."
)


def reference_text(estimate: CostEstimate) -> str:
    """The total in the client's currency, as a locked statement written by code."""
    ref = estimate.reference
    assert ref is not None
    return REFERENCE_TEXT.format(
        total=format_money(estimate.total, estimate.currency),
        amount=f"{ref.amount:,.0f}",
        currency=ref.currency,
        date=format_date(date.fromisoformat(ref.date)),
        rate=f"{ref.rate:.{config.FX_RATE_DECIMALS}f}",
        source=ref.source,
    )


HOLIDAYS_TEXT = "Dates skip weekends and national public holidays in {country}: {dates}."
NO_HOLIDAYS_TEXT = (
    "Dates skip weekends and national public holidays in {country}; none fall in this period."
)


def holidays_text(schedule: Schedule) -> str:
    """The checked holidays, as a locked statement written by code."""
    country = schedule.holidays_country or "the client's country"
    if not schedule.holidays:
        return NO_HOLIDAYS_TEXT.format(country=country)
    dates = [format_date(d) for d in schedule.holidays]
    listed = dates[0] if len(dates) == 1 else f"{', '.join(dates[:-1])} and {dates[-1]}"
    return HOLIDAYS_TEXT.format(country=country, dates=listed)


def schedule_texts(schedule: Schedule) -> list[CalculatedText]:
    texts: list[CalculatedText] = [
        (
            TIMELINE_SECTION,
            f"Stage {p.no}: {format_date(p.start)} to {format_date(p.end)} "
            f"({p.working_days} working days).",
        )
        for p in schedule.phases
    ]
    working_days = sum(p.working_days for p in schedule.phases)
    if schedule.holidays_checked:
        texts.append((TIMELINE_SECTION, holidays_text(schedule)))
    go_live = (
        f"Go-live: {format_date(schedule.go_live)}, "
        f"{working_days} working days after the start on {format_date(schedule.start)}."
    )
    return [*texts, (TIMELINE_SECTION, go_live)]


def phase_days(estimate: CostEstimate | None, efforts: list[PhaseEffort]) -> list[float]:
    """Working days per phase: the cost calculator's locked days, else the sized weeks."""
    if estimate is not None:
        return [p.days for p in estimate.phases]
    return [float(d) for d in stage_days(efforts)]


def duration_texts(days: list[float]) -> list[CalculatedText]:
    """Without a start date the dates stay TO CONFIRM, but the duration is still known."""
    working_days = sum(max(math.ceil(d), 1) for d in days)
    weeks = working_days / config.WORKING_DAYS_PER_WEEK
    unit = "week" if weeks == 1 else "weeks"
    shown = f"{round(weeks, config.WEEKS_DECIMALS):g}"
    text = DURATION_TEXT.format(weeks=f"{shown} {unit}", days=working_days)
    return [(TIMELINE_SECTION, text)]


def effort_texts(efforts: list[PhaseEffort]) -> list[CalculatedText]:
    """Without a day rate the cost stays TO CONFIRM, but the effort is still known."""
    days = stage_days(efforts)
    engineer_days = sum(e.engineers * d for e, d in zip(efforts, days, strict=True))
    phases = f"{len(efforts)} stage" + ("" if len(efforts) == 1 else "s")
    text = EFFORT_TEXT.format(engineer_days=format_number(engineer_days), phases=phases)
    return [(COST_SECTION, text)]


def calculated_texts(
    estimate: CostEstimate | None,
    schedule: Schedule | None,
    efforts: list[PhaseEffort] | None = None,
) -> list[CalculatedText]:
    """Every code-made claim, from the locked numbers. The wording lives only in this module."""
    sized = efforts or []
    if estimate is not None:
        cost = cost_texts(estimate)
    else:
        cost = effort_texts(sized) if sized else []
    if schedule is not None:
        dates = schedule_texts(schedule)
    else:
        days = phase_days(estimate, sized)
        dates = duration_texts(days) if days else []
    return [*cost, *dates]


def not_drafted_claim(claim_id: str, section: Section) -> Claim:
    text = ASSUMPTION_PREFIX + NOT_DRAFTED.format(section=SECTION_TITLES[section].lower())
    return Claim(id=claim_id, section=section, text=text, origin="assumption")


def fill_empty_sections(claims: list[Claim]) -> list[Claim]:
    """No section of a draft is ever empty: a gap becomes a TO CONFIRM line written by code."""
    filled = list(claims)
    for section in get_args(Section):
        if not any(c.section == section for c in filled):
            filled.append(not_drafted_claim(next_claim_id(filled), section))
    return filled


def code_assumptions(estimate: CostEstimate | None, schedule: Schedule | None) -> list[str]:
    """Gaps that code knows about, so they appear as TO CONFIRM instead of being guessed."""
    gaps = []
    if estimate is None:
        gaps.append(MISSING_COST)
    if schedule is None:
        gaps.append(MISSING_START)
    elif not schedule.holidays_checked:
        gaps.append(HOLIDAYS_NOT_CHECKED)
    return gaps


def locked_claim(claim_id: str, section: Section, text: str) -> Claim:
    return Claim(id=claim_id, section=section, text=text, origin="calculated", locked=True)


def assumption_claim(claim_id: str, text: str) -> Claim:
    return Claim(
        id=claim_id, section="assumptions", text=ASSUMPTION_PREFIX + text, origin="assumption"
    )


def assemble_claims(
    drafts: list[DraftClaim],
    estimate: CostEstimate | None,
    schedule: Schedule | None = None,
    efforts: list[PhaseEffort] | None = None,
) -> list[Claim]:
    """Number the model's claims, then add code's assumptions, the locked calculated claims
    and, for any section still empty, a TO CONFIRM line.

    A model cannot mark its own text as calculated, so such a claim becomes `derived`.
    """
    claims: list[Claim] = []
    for draft in drafts:
        origin = "derived" if draft.origin == "calculated" else draft.origin
        claim = tagged(
            Claim(
                id=next_claim_id(claims),
                section=draft.section,
                text=draft.text,
                origin=origin,
                quote=draft.quote,
                covers=list(draft.covers),
            )
        )
        if claim.origin == "assumption" and has_assumption(claims, claim.text):
            continue  # the same assumption once is enough
        claims.append(claim)
    for gap in code_assumptions(estimate, schedule):
        if not has_assumption(claims, gap):
            claims.append(assumption_claim(next_claim_id(claims), gap))
    for section, text in calculated_texts(estimate, schedule, efforts):
        claims.append(locked_claim(next_claim_id(claims), section, text))
    return fill_empty_sections(claims)


def rebuild_calculated(
    claims: list[Claim],
    estimate: CostEstimate | None,
    schedule: Schedule | None = None,
    efforts: list[PhaseEffort] | None = None,
) -> list[Claim]:
    """Recreate every calculated claim from the numbers, keeping existing ids where possible."""
    texts = iter(calculated_texts(estimate, schedule, efforts))
    rebuilt: list[Claim] = []
    for claim in claims:
        if claim.origin != "calculated":
            rebuilt.append(claim)
            continue
        item = next(texts, None)
        if item is not None:
            rebuilt.append(locked_claim(claim.id, *item))
    for section, text in texts:
        rebuilt.append(locked_claim(next_claim_id(rebuilt), section, text))
    return rebuilt


def find_claim(claims: list[Claim], claim_id: str | None) -> Claim | None:
    return next((c for c in claims if c.id == claim_id), None)


TAG_TEXT = re.compile(r"\bTO CONFIRM\b\s*[:\-]?\s*")  # a tag's own words, written into text
LEADING_PREFIXES = re.compile(r"^(?:\s*confirm with the client\s*:\s*)+", re.IGNORECASE)


def statement_text(text: str, assumption: bool) -> str:
    """Code writes the "Confirm with the client:" prefix, once, and only on an assumption.
    Tag words ("TO CONFIRM") and repeated prefixes a model wrote into the text are removed."""
    body = LEADING_PREFIXES.sub("", TAG_TEXT.sub("", text)).strip()
    body = LEADING_PREFIXES.sub("", body).strip()
    return ASSUMPTION_PREFIX + body if assumption else body


def grounded_assumption(text: str, source: str) -> bool:
    """A drafted TO CONFIRM line is grounded when most of its content words come from the
    source (brief and case file) or config.CLIENT_QUESTION_WORDS."""
    known = stems(source) | stems(" ".join(config.CLIENT_QUESTION_WORDS))
    words = {w for w in stems(statement_text(text, False)) if len(w) >= 4}
    if not words:
        return True
    return len(words & known) / len(words) >= config.DRAFT_ASSUMPTION_COVERAGE


# "Phase 1", "Phases 1 to 3": our delivery stages, as the Proposal Writer or the Revision
# Editor may still call them. Only "phase" followed by a number is ours; the client's own
# "second phase" has no number and stays as written.
PHASE_RANGE = re.compile(r"\b(P|p)hases(\s+\d+(?:\s*(?:,|to|and|through|-|–)\s*\d+)+)\b")
PHASE_ONE = re.compile(r"\b(P|p)hase(\s+\d+)\b")


def stage_words(text: str) -> str:
    """Our delivery phases are called stages: "Phase 1" becomes "Stage 1", "Phases 1 to 3"
    becomes "Stages 1 to 3", keeping the capital."""

    def stages(match: re.Match[str]) -> str:
        return ("S" if match.group(1) == "P" else "s") + "tages" + match.group(2)

    def stage(match: re.Match[str]) -> str:
        return ("S" if match.group(1) == "P" else "s") + "tage" + match.group(2)

    return PHASE_ONE.sub(stage, PHASE_RANGE.sub(stages, text))


def clean_statements(claims: list[Claim]) -> list[Claim]:
    """Every statement's text as code writes it (see statement_text). Locked claims are code's
    own and never change."""
    cleaned = []
    for claim in claims:
        text = statement_text(claim.text, claim.origin == "assumption")
        if claim.origin != "brief":  # the client's own words stay as written
            text = stage_words(text)
        if not claim.locked and text and text != claim.text:
            claim = claim.model_copy(update={"text": text})
        cleaned.append(claim)
    return cleaned


def normalize_text(text: str) -> str:
    """For spotting near-identical texts: lower case, no punctuation, no "Confirm with the
    client:" prefix, single spaces."""
    plain = text.strip().removeprefix(ASSUMPTION_PREFIX.strip()).lower()
    plain = plain.removeprefix(ASSUMPTION_PREFIX.strip().lower())
    return " ".join(NOT_WORD_OR_SPACE.sub(" ", plain).split())


def states_status(text: str) -> bool:
    """True when a text says something is already done or in place (config.STATUS_PHRASES)."""
    return STATUS.search(text or "") is not None


def says_read_only(text: str) -> bool:
    return READ_ONLY.search(text or "") is not None


SCHEDULE = re.compile("|".join(re.escape(p) for p in config.SCHEDULE_PHRASES), re.IGNORECASE)


def mentions_schedule(text: str) -> bool:
    """True when a text is about the dates (config.SCHEDULE_PHRASES)."""
    return SCHEDULE.search(text or "") is not None


def mentions_pricing(text: str) -> bool:
    """True when a text names a pricing model: fixed price, a cap or ceiling, time and materials."""
    return PRICING.search(text or "") is not None


def states_commercial_fact(text: str) -> bool:
    """True when a sentence is about contract type, rate, price, cost, team size or dates."""
    return COMMERCIAL_FACT.search(text) is not None


def is_protected(claim: Claim) -> bool:
    """Claims the Bid Manager may never replace or remove: the client's own facts, code's
    numbers, and anything about the commercial terms or the dates. A statement the Bid Manager
    wrote to answer an objection stays its own to edit, wherever its section is."""
    if claim.answers:
        return claim.locked or states_commercial_fact(claim.text)
    return (
        claim.locked
        or claim.origin in PROTECTED_ORIGINS
        or claim.section in PROTECTED_SECTIONS
        or states_commercial_fact(claim.text)
    )


def promises_our_terms(text: str) -> bool:
    """True when a statement promises one of our own terms (config.COMMITMENT_PHRASES)."""
    return COMMITMENT.search(text or "") is not None


def tagged(claim: Claim) -> Claim:
    """A claim in Assumptions, or starting "Confirm with the client:", is an assumption and
    shows the TO CONFIRM tag. A statement that promises our own terms (change requests,
    encryption, access, acceptance) shows OUR COMMITMENT. Calculated claims never change."""
    is_assumption = claim.section == "assumptions" or claim.text.strip().lower().startswith(
        ASSUMPTION_PREFIX.strip().lower()
    )
    if claim.locked or claim.origin in ("assumption", "commitment"):
        return claim
    if is_assumption:
        return claim.model_copy(update={"origin": "assumption", "quote": None})
    if claim.origin in PROMISE_ORIGINS and promises_our_terms(claim.text):
        return claim.model_copy(update={"origin": "commitment", "quote": None})
    return claim


def no_unstated_basis(claims: list[Claim], contract_type: str | None) -> list[Claim]:
    """No contract type in the case file: every unlocked statement that names a commercial
    basis (fixed price, time and materials, a cap, not-to-exceed) is replaced by one TO CONFIRM
    line, "Confirm with the client: the commercial basis for the engagement", at the place of
    the first. With a contract type, nothing changes here."""
    if contract_type:
        return claims
    kept: list[Claim] = []
    asked = False
    for claim in claims:
        if claim.locked or not BASIS_TERMS.search(claim.text):
            kept.append(claim)
        elif not asked:
            asked = True
            kept.append(
                claim.model_copy(
                    update={
                        "text": ASSUMPTION_PREFIX + UNSTATED_BASIS,
                        "origin": "assumption",
                        "quote": None,
                        "section": "assumptions",
                    }
                )
            )
    return kept


def honest_commercial_model(
    claims: list[Claim], contract_type: str | None, brief: str
) -> list[Claim]:
    """A cap, ceiling or not-to-exceed the brief never mentions is invented: such a claim
    becomes the plain contract type from the brief's flag, or an assumption if it is unclear.
    The plain contract-type statement itself is code-checked, so it is never re-tagged."""
    kind = CONTRACT_WORDS.get(contract_type or "")
    plain = normalize_text(COMMERCIAL_MODEL_TEXT.format(kind=kind)) if kind else None
    honest = []
    for claim in claims:
        if plain and not claim.locked and normalize_text(claim.text) == plain:
            # The contract type code read from the brief, stated plainly: never TO CONFIRM,
            # even when the writer marked it FROM BRIEF with a quote that is not word for word.
            honest.append(claim.model_copy(update={"origin": "derived", "quote": None}))
        elif CAP_TERMS.search(brief) or claim.locked or not CAP_TERMS.search(claim.text):
            honest.append(claim)
        elif kind is not None:
            text = COMMERCIAL_MODEL_TEXT.format(kind=kind)
            honest.append(
                claim.model_copy(update={"text": text, "origin": "derived", "quote": None})
            )
        else:
            update = {
                "text": ASSUMPTION_PREFIX + UNKNOWN_MODEL,
                "origin": "assumption",
                "quote": None,
            }
            honest.append(claim.model_copy(update=update))
    return honest


def statement_words(text: str) -> set[str]:
    """A statement's words for the near-duplicate check: normalized, without filler words."""
    return {w for w in normalize_text(text).split() if w not in config.DUPLICATE_STOPWORDS}


def action_words(text: str) -> set[str]:
    return {w for w in normalize_text(text).split() if w not in config.CLIENT_ACTION_STOPWORDS}


def same_client_action(first: str, second: str) -> bool:
    """True when two client actions ask for the same thing: their word sets, without
    config.CLIENT_ACTION_STOPWORDS, overlap by at least config.CLIENT_ACTION_SIMILARITY."""
    if normalize_text(first) == normalize_text(second):
        return True
    one, two = action_words(first), action_words(second)
    if not one or not two:
        return False
    return len(one & two) / len(one | two) >= config.CLIENT_ACTION_SIMILARITY


STEM_ENDINGS = ("ion", "ing", "ed", "es", "ly", "s")


def stem(word: str) -> str:
    """A light stem so "message" and "messages", "detected" and "detection" match."""
    for ending in STEM_ENDINGS:
        if len(word) > len(ending) + 2 and word.endswith(ending):
            word = word[: -len(ending)]
            break
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


def stems(text: str) -> set[str]:
    stop = {*config.DUPLICATE_STOPWORDS, *config.OBJECTION_STOPWORDS}
    return {stem(w) for w in normalize_text(text).split() if w not in stop}


def restates(claims: list[Claim], text: str) -> bool:
    """True when a new statement restates a claim already in the draft: their word stems
    overlap by at least config.RESTATED_SIMILARITY (shared over all), with at least
    config.RESTATED_MIN_WORDS stems in common."""
    words = stems(text)
    for claim in claims:
        other = stems(claim.text)
        shared = len(words & other)
        if shared < config.RESTATED_MIN_WORDS:
            continue
        if shared / len(words | other) >= config.RESTATED_SIMILARITY:
            return True
    return False


def near_duplicate(claims: list[Claim], text: str, skip: str | None = None) -> bool:
    """True when the text says what a statement already in the draft says: their word sets
    overlap by at least config.NEAR_DUPLICATE_SIMILARITY, in any section."""
    words = statement_words(text)
    if not words:
        return False
    for claim in claims:
        if claim.id == skip:
            continue
        other = statement_words(claim.text)
        if other and len(words & other) / len(words | other) >= config.NEAR_DUPLICATE_SIMILARITY:
            return True
    return False


def has_assumption(claims: list[Claim], text: str) -> bool:
    wanted = normalize_text(text)
    return any(c.origin == "assumption" and normalize_text(c.text) == wanted for c in claims)


def same_text(old: str, new: str) -> bool:
    """A replace that says the same thing: equal after trimming and case folding (an
    assumption's "Confirm with the client:" prefix aside)."""

    def plain(text: str) -> str:
        folded = text.strip().casefold()
        return folded.removeprefix(ASSUMPTION_PREFIX.strip().casefold()).strip()

    return plain(old) == plain(new)


def apply_change(
    claims: list[Claim],
    change: Change,
    fallback: Section | None = None,
    forced: Section | None = None,
    read_only_allowed: bool = True,
) -> ChangeOutcome:
    """Apply one Bid Manager change. Locked, protected and unknown claims are refused, never
    edited; commercial facts can only arrive as an assumption ("Confirm with the client: ...").
    `fallback` is the section of the claim the objection points to, for an added statement."""
    # "add" and "assume" make a new claim: code assigns its id, so any claim_id is ignored.
    target = find_claim(claims, change.claim_id) if change.action in ("replace", "remove") else None
    if change.action in ("replace", "remove"):
        if target is None:
            return ChangeOutcome(claims, refused="unknown_claim")
        if target.locked:
            return ChangeOutcome(claims, refused="locked")
        if is_protected(target):
            return ChangeOutcome(claims, refused="protected")
    if change.action == "replace" and target is not None and same_text(target.text, change.text):
        return ChangeOutcome(claims, refused="no_change")  # never counts as an answer
    # Pricing is Lumen Works' decision: no statement or assumption from the Bid Manager may name
    # a pricing model. The contract-type statement code writes is never a Bid Manager change.
    if change.action in ("replace", "add", "assume") and mentions_pricing(change.text):
        return ChangeOutcome(claims, refused="decision")
    # No invented status: a revision never states that work or a system is already done.
    if change.action in ("replace", "add", "assume") and states_status(change.text):
        return ChangeOutcome(claims, refused="status")
    if change.action in ("replace", "add", "assume") and says_read_only(change.text):
        if not read_only_allowed:
            return ChangeOutcome(claims, refused="unsupported")
    if change.action in ("replace", "add") and states_commercial_fact(change.text):
        return ChangeOutcome(claims, refused="protected")
    if change.action == "remove" and target is not None:
        return ChangeOutcome([c for c in claims if c.id != target.id])
    if change.action in ("add", "assume") and (
        near_duplicate(claims, change.text) or restates(claims, change.text)
    ):
        return ChangeOutcome(claims, refused="duplicate")
    if (
        change.action == "replace"
        and target is not None
        and near_duplicate(claims, change.text, skip=target.id)
    ):
        return ChangeOutcome(claims, refused="duplicate")
    if change.action == "replace" and target is not None and target.answers:
        # Its own answer, edited in place: same id, section and tag.
        updated = target.model_copy(update={"text": change.text})
        return ChangeOutcome([updated if c.id == target.id else c for c in claims])
    if change.action == "replace" and target is not None:
        updated = tagged(
            target.model_copy(update={"text": change.text, "origin": "proposal", "quote": None})
        )
        return ChangeOutcome([updated if c.id == target.id else c for c in claims])
    if change.action == "assume" and has_assumption(claims, change.text):
        return ChangeOutcome(claims, refused="duplicate")
    return ChangeOutcome([*claims, new_claim(claims, change, None, fallback, forced)])


def new_claim(
    claims: list[Claim],
    change: Change,
    near: Claim | None,
    fallback: Section | None = None,
    forced: Section | None = None,
) -> Claim:
    answers = change.objection_id or None
    if forced is not None:
        # An answer to a checklist line, in the section code chose: our own term is OUR
        # COMMITMENT; what the client must settle (an "assume", or Assumptions) is TO CONFIRM.
        client_must_settle = forced == "assumptions" or change.action == "assume"
        return Claim(
            id=next_claim_id(claims),
            section=forced,
            text=change.text,
            origin="assumption" if client_must_settle else "commitment",
            answers=answers,
        )
    if change.action == "assume":
        text = change.text.removeprefix(ASSUMPTION_PREFIX)
        return Claim(
            id=next_claim_id(claims),
            section="assumptions",
            text=ASSUMPTION_PREFIX + text,
            origin="assumption",
            answers=answers,
        )
    near_section = near.section if near is not None else None
    section = change.section or fallback or near_section or DEFAULT_ADD_SECTION
    claim = Claim(
        id=next_claim_id(claims),
        section=section,
        text=change.text,
        origin="proposal",
        answers=answers,
    )
    return tagged(claim)
