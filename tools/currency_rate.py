"""Currency rate tool: the reference exchange rate between two currencies on a date.

Source: the free public exchange-rate API (European Central Bank reference rates, no key). Code
calls it when the client's country uses another currency than the proposal; the result is a
locked "for reference" line written by code. If the currency is not covered or the call fails,
nothing is added and the step says so. With PUBLIC_TOOLS=off it does not run.
"""

import asyncio
import time
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import config
from schemas.cost import CurrencyReference
from tools.public_http import get_json, http_client

NAME = "currency_rate"


@dataclass(frozen=True)
class RateLookup:
    source_currency: str
    target_currency: str
    day: date
    reference: CurrencyReference | None
    ms: int
    note: str = ""

    def tool_input(self) -> dict[str, Any]:
        return {
            "from": self.source_currency,
            "to": self.target_currency,
            "date": self.day.isoformat(),
        }

    def tool_result(self) -> dict[str, Any]:
        if self.reference is None:
            return {"note": self.note}
        return {
            "rate": self.reference.rate,
            "date": self.reference.date,
            "source": self.reference.source,
        }


def rounded(value: float, places: int) -> float:
    step = Decimal(1).scaleb(-places)
    return float(Decimal(str(value)).quantize(step, rounding=ROUND_HALF_UP))


async def reference_rate(
    total: float, source_currency: str, target_currency: str, day: date
) -> RateLookup:
    """The total in the client's currency at the reference rate of the day (or the last
    business day before it, as the source answers), rounded by code."""
    started = time.monotonic()

    def lookup(reference: CurrencyReference | None, note: str = "") -> RateLookup:
        ms = round((time.monotonic() - started) * 1000)
        return RateLookup(source_currency, target_currency, day, reference, ms, note)

    if not config.public_tools_on():
        return lookup(None, "public tools are off")
    url = config.FX_API_URL.format(date=day.isoformat())
    params = {"from": source_currency, "to": target_currency}
    try:
        async with http_client() as client:
            answer = await asyncio.wait_for(
                get_json(client, url, params), config.PUBLIC_TOOL_BUDGET_S
            )
    except TimeoutError:
        answer = None  # too slow: nothing is added
    rate = answer.get("rates", {}).get(target_currency) if isinstance(answer, dict) else None
    if not isinstance(rate, int | float) or rate <= 0:
        return lookup(None, "currency not covered or no answer")
    reference = CurrencyReference(
        currency=target_currency,
        amount=rounded(total * rate, 0),
        rate=rounded(rate, config.FX_RATE_DECIMALS),
        date=str(answer.get("date") or day.isoformat()),
        source=config.FX_SOURCE,
    )
    return lookup(reference)
