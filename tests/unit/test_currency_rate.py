"""The currency rate tool and the reference line (Phase 5, item 3). Fake HTTP only."""

import asyncio
from collections.abc import Iterator
from datetime import date

import httpx2
import pytest

from domain.claims import calculated_texts
from domain.cost import estimate_cost
from schemas.cost import PhaseEffort
from tools import public_http
from tools.currency_rate import reference_rate

# The rate API's answer shape, as the live API returned it.
RATE = {"amount": 1.0, "base": "USD", "date": "2026-11-27", "rates": {"EUR": 0.91266}}


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Answers like the rate API: a rate for EUR, 404 for a currency it does not cover."""
    monkeypatch.setenv("PUBLIC_TOOLS", "on")
    urls: list[str] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        urls.append(str(request.url))
        if request.url.params.get("to") == "EUR":
            return httpx2.Response(200, json=RATE)
        return httpx2.Response(404, json={"message": "not found"})

    public_http.use_transport(httpx2.MockTransport(answer))
    yield urls
    public_http.use_transport(None)


def estimate():  # noqa: ANN201
    return estimate_cost([PhaseEffort(no=1, engineers=2, weeks=4)], 600, "USD")


def test_a_covered_currency_gives_a_rounded_reference_with_its_source(api: list[str]) -> None:
    found = asyncio.run(reference_rate(24000, "USD", "EUR", date(2026, 11, 29)))
    assert found.reference is not None
    assert (found.reference.amount, found.reference.rate) == (21904.0, 0.9127)
    assert found.reference.date == "2026-11-27"  # the last business day, as the source answers
    assert found.tool_result()["source"] == "European Central Bank reference rate"
    assert "from=USD" in api[0] and "to=EUR" in api[0] and "2026-11-29" in api[0]


def test_the_reference_line_is_a_locked_calculated_statement(api: list[str]) -> None:
    found = asyncio.run(reference_rate(24000, "USD", "EUR", date(2026, 11, 29)))
    with_ref = estimate().model_copy(update={"reference": found.reference})
    texts = [text for _, text in calculated_texts(with_ref, None)]
    assert (
        "For reference: $24,000 is about 21,904 EUR at the Fri Nov 27, 2026 rate of 0.9127 "
        "(European Central Bank reference rate)." in texts
    )
    assert not any(t.startswith("For reference") for _, t in calculated_texts(estimate(), None))


def test_an_uncovered_currency_or_a_failed_call_adds_nothing(api: list[str]) -> None:
    found = asyncio.run(reference_rate(24000, "USD", "PKR", date(2026, 11, 29)))
    assert found.reference is None and found.note == "currency not covered or no answer"
    assert len(api) == 2  # tried and retried
    assert found.tool_result() == {"note": "currency not covered or no answer"}


def test_public_tools_off_adds_nothing() -> None:
    found = asyncio.run(reference_rate(24000, "USD", "EUR", date(2026, 11, 29)))
    assert (found.reference, found.note) == (None, "public tools are off")


def test_the_same_currency_needs_no_lookup() -> None:
    from services.draft import rate_lookup

    assert asyncio.run(rate_lookup("United States", estimate(), date(2026, 11, 29))) is None
    assert asyncio.run(rate_lookup("Germany", None, date(2026, 11, 29))) is None
