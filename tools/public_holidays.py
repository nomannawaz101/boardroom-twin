"""Public holidays tool: the national public holidays of a country between two dates.

Sources, in order: the free public holiday API (no key), then the holidays library (offline),
then none. The source that answered is recorded on the step. Code calls this tool itself
before the dates are worked out; no model chooses the holidays. With PUBLIC_TOOLS=off it does
not run at all, and the run behaves as it did before the tool existed.
"""

import asyncio
import time
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

import holidays as holiday_library

import config
from tools.public_http import get_json, http_client, use_transport

NAME = "public_holidays"
__all__ = ["NAME", "national_holidays", "use_transport"]
Source = Literal["api", "library", "none"]


@dataclass(frozen=True)
class HolidayLookup:
    country: str  # ISO code
    start: date
    end: date
    dates: tuple[date, ...]  # national public holidays between start and end, sorted
    source: Source
    ms: int
    note: str = ""

    @property
    def checked(self) -> bool:
        return self.source != "none"

    def tool_input(self) -> dict[str, Any]:
        return {
            "country": self.country,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
        }

    def tool_result(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "holidays": [d.isoformat() for d in self.dates],
            "source": self.source,
        }
        if self.note:
            result["note"] = self.note
        return result


def national(entry: Any) -> date | None:  # noqa: ANN401 - one item of the API's JSON list
    """A national public holiday from the API, or None. Regional ones (global false) are left
    out: a team works across the country."""
    if not isinstance(entry, dict) or not entry.get("global"):
        return None
    if "Public" not in (entry.get("types") or ["Public"]):
        return None
    try:
        return date.fromisoformat(str(entry.get("date")))
    except ValueError:
        return None


async def from_api(country: str, years: list[int]) -> set[date] | None:
    if country not in config.HOLIDAY_API_COUNTRIES:
        return None
    urls = [config.HOLIDAYS_API_URL.format(year=year, country=country) for year in years]
    try:
        async with http_client() as client:
            answers = await asyncio.wait_for(
                asyncio.gather(*(get_json(client, url) for url in urls)),
                config.PUBLIC_TOOL_BUDGET_S,
            )
    except TimeoutError:
        return None  # too slow: the library answers instead
    if any(not isinstance(answer, list) for answer in answers):
        return None
    return {day for answer in answers for day in map(national, answer) if day is not None}


def from_library(country: str, years: list[int]) -> set[date] | None:
    try:
        return set(holiday_library.country_holidays(country, years=years).keys())
    except (NotImplementedError, KeyError, AttributeError):
        return None


async def national_holidays(
    country: str, start: date, end: date, library_only: bool = False
) -> HolidayLookup:
    """The national public holidays between start and end (both included), and their source.
    `library_only`: a country outside the form's list asks only the pure-Python library."""
    started = time.monotonic()

    def lookup(days: set[date] | None, source: Source, note: str = "") -> HolidayLookup:
        found = tuple(sorted(d for d in days or set() if start <= d <= end))
        ms = round((time.monotonic() - started) * 1000)
        return HolidayLookup(country, start, end, found, source, ms, note)

    if not config.public_tools_on():
        return lookup(None, "none", "public tools are off")
    if not country:
        return lookup(None, "none", "no country")
    years = list(range(start.year, end.year + 1))
    days = None if library_only else await from_api(country, years)
    if days is not None:
        return lookup(days, "api")
    days = from_library(country, years)
    if days is not None:
        return lookup(days, "library")
    return lookup(None, "none", "no source answered")
