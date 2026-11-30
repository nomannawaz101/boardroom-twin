"""The duration the brief states, found and parsed by code, and the plan compared with it.

"8 to 10 months", "8–10 months", "12 weeks", "within a quarter", "6 months" or a deadline
("by 1 March 2027", when a start date is known) become working days. A range gives the lower
end as the minimum and the upper end as the plan length. Pure code.

Only the length of the engagement itself counts. A sentence about a service level, a policy or
another period ("a first answer within 3 working days", "returns accepted within 30 days",
"cases are kept for 24 months", "a 30-day warranty period") is never the project's duration,
and neither is a milestone ("a first release after about four months"). Everything is decided
by general words; no brief, client or country is known here.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from domain.timeline import count_working_days

WORKING_DAYS = {"day": 1.0, "week": 5.0, "month": 21.7, "quarter": 65.0, "year": 260.0}
MARGIN = 0.25  # a plan more than 25 percent outside the stated duration is not settled
UNIT = r"(working days?|business days?|days?|weeks?|months?|quarters?|years?)"
NUMBER = r"(\d+(?:\.\d+)?)"
RANGE = re.compile(rf"{NUMBER}\s*(?:to|-|\u2013|\u2014)\s*{NUMBER}\s*{UNIT}\b", re.IGNORECASE)
SINGLE = re.compile(rf"{NUMBER}\s*{UNIT}\b", re.IGNORECASE)
WORDED = re.compile(r"\b(a|one|two|three|four)\s+(quarters?|years?)\b", re.IGNORECASE)
WORDS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4}
DEADLINE = re.compile(
    r"\b(?:by|before|no later than)\s+"
    r"(\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4})"
)
DATE_FORMATS = ("%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y")
LABELLED = re.compile(
    r"^[ \t#*>\-]*(?:target\s+)?(?:duration|timeline|timeframe|time\s*frame|delivery window)"
    r"\b[ \t:\-\u2013]*(?P<rest>[^\n]+)$",
    re.IGNORECASE | re.MULTILINE,
)
# The engagement itself: a sentence must name it for its span to be the project's length.
PROJECT = re.compile(
    r"\b(?:project|engagement|programme|program|deliver\w*|implementation|implement\w*|"
    r"roll[- ]?out|build|go[- ]live|timeline|timeframe|target duration|duration)\b",
    re.IGNORECASE,
)
# How long something takes: enough with weeks, months, quarters or years, never with days.
TAKES = re.compile(
    rf"\b(?:takes?|will take|expected to take|expect\w*(?:\s+(?:about|around|roughly|"
    rf"approximately))?\s+{NUMBER}\s+(?:weeks?|months?)|over\s+(?:about\s+)?{NUMBER}\s+"
    rf"(?:weeks?|months?))\b",
    re.IGNORECASE,
)
# A service level, a policy, a period that is not the project, or a milestone inside it.
NOT_A_PLAN = re.compile(
    r"\b(?:ago|last|past|since|every|each|per|monthly|weekly|daily|annual\w*|retain\w*|"
    r"retention|kept for|warranty|support period|hypercare|notice|"
    r"answer\w*|repl(?:y|ies|ied)|respond\w*|response\w*|resolv\w*|resolution|tickets?|"
    r"cases?|complaints?|SLA|availability|uptime|returns?|refund\w*|accepted within|"
    r"eligib\w*|payment terms|invoic\w*|due|"
    r"first release|initial release|first version|MVP|pilot|milestone)\b",
    re.IGNORECASE,
)
LONG_UNIT = re.compile(r"\b(?:weeks?|months?|quarters?|years?)\b", re.IGNORECASE)
SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")
QUOTE_MAX = 120


@dataclass(frozen=True)
class StatedDuration:
    quote: str  # the brief's own words, exactly as written
    min_days: int  # working days
    max_days: int


def unit_days(unit: str) -> float:
    word = unit.lower().replace("working ", "").replace("business ", "").rstrip("s")
    if word == "day" and not re.match(r"(working|business)", unit, re.IGNORECASE):
        return 5 / 7  # calendar days
    return WORKING_DAYS[word]


def parsed(text: str, start: date | None) -> tuple[int, int] | None:
    """Working days (minimum, plan length) for the first duration phrase in a short text."""
    found = RANGE.search(text)
    if found:
        low, high, unit = float(found.group(1)), float(found.group(2)), found.group(3)
        per = unit_days(unit)
        return round(min(low, high) * per), round(max(low, high) * per)
    found = WORDED.search(text)
    if found:
        days = round(WORDS[found.group(1).lower()] * unit_days(found.group(2)))
        return days, days
    found = SINGLE.search(text)
    if found:
        days = round(float(found.group(1)) * unit_days(found.group(2)))
        return days, days
    found = DEADLINE.search(text)
    if found and start is not None:
        deadline = deadline_date(found.group(1))
        if deadline is not None and deadline > start:
            days = count_working_days(start, deadline)
            return days, days
    return None


def deadline_date(text: str) -> date | None:
    cleaned = text.replace(",", "")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def quote_of(text: str) -> str:
    text = text.strip()
    return text if len(text) <= QUOTE_MAX else ""


def stated_duration(brief: str, start: date | None) -> StatedDuration | None:
    """The duration the brief states: a labelled line first ("Target duration: 8–10 months"),
    then the first sentence that talks about the work's length. None when there is none."""
    for match in LABELLED.finditer(brief):
        if NOT_A_PLAN.search(match.group(0)):
            continue
        days = parsed(match.group("rest"), start)
        quote = quote_of(match.group(0))
        if days and quote and days[1] > 0:
            return StatedDuration(quote.lstrip(" \t#*>-"), *days)
    for sentence in SENTENCE.findall(brief):
        if not names_the_engagement(sentence):
            continue
        days = parsed(sentence, start)
        if days and days[1] > 0:
            phrase = next(
                (
                    m.group(0)
                    for p in (RANGE, WORDED, SINGLE, DEADLINE)
                    if (m := p.search(sentence))
                ),
                "",
            )
            quote = quote_of(sentence) or phrase
            return StatedDuration(quote, *days)
    return None


def names_the_engagement(sentence: str) -> bool:
    """A sentence whose span can be the project's length: it names the engagement (a project
    word with any span, a deadline included), or says how long the work takes in weeks or
    longer. Never a sentence about a service level, a policy or a milestone."""
    if NOT_A_PLAN.search(sentence):
        return False
    if PROJECT.search(sentence):
        return True
    return bool(TAKES.search(sentence) and LONG_UNIT.search(sentence))


def plan_differs(planned_days: int, stated: StatedDuration | None) -> bool:
    """More than 25 percent below the minimum or above the plan length the brief states."""
    if stated is None or planned_days <= 0:
        return False
    return planned_days < stated.min_days * (1 - MARGIN) or planned_days > stated.max_days * (
        1 + MARGIN
    )


def duration_statement(stated: StatedDuration, planned_days: int) -> str:
    return f'The brief states "{stated.quote}"; this plan covers {planned_days} working days.'


PLANNED_DAYS = re.compile(r"^Duration:.*?\((\d+) working days\)")


def planned_working_days(schedule: object, estimate: object, claims: Sequence[object] = ()) -> int:
    """Working days the plan covers: the schedule's stages, else the estimate's stage days, else
    the Delivery Manager's stage days as code wrote them in the locked "Duration: ... (N working
    days)" statement. With no day rate and no start date there is no estimate or schedule, but
    the plan still has a length."""
    phases = getattr(schedule, "phases", None) or []
    if phases:
        return sum(int(p.working_days) for p in phases)
    days = round(sum(p.days for p in getattr(estimate, "phases", None) or []))
    if days:
        return days
    for claim in claims:
        found = PLANNED_DAYS.search(str(getattr(claim, "text", "")))
        if found and getattr(claim, "locked", False):
            return int(found.group(1))
    return 0


def stated_phrase(stated: StatedDuration) -> str:
    """The duration in the brief's quote, dashes as "to": "8 to 10 months"."""
    for pattern in (RANGE, WORDED, SINGLE, DEADLINE):
        found = pattern.search(stated.quote)
        if found:
            return re.sub(r"\s*[\u2013\u2014-]\s*", " to ", found.group(0)).strip()
    return stated.quote


def comparison_text(stated: StatedDuration, planned: int) -> str:
    """ "The plan covers 215 working days; the brief states 8 to 10 months (174 to 217 working
    days)." """
    days = (
        f"{stated.min_days} to {stated.max_days}"
        if stated.min_days != stated.max_days
        else f"{stated.max_days}"
    )
    return (
        f"The plan covers {planned} working days; the brief states "
        f"{stated_phrase(stated)} ({days} working days)."
    )


def from_case_file(case_file: object) -> StatedDuration | None:
    quote = getattr(case_file, "duration_quote", None)
    low = getattr(case_file, "duration_min_days", None)
    high = getattr(case_file, "duration_max_days", None)
    if not quote or not high:
        return None
    return StatedDuration(quote, int(low or high), int(high))
