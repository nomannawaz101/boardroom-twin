"""The public holidays tool and the dates built on it (Phase 5, item 1). Fake HTTP only: the
network is replaced by a fake transport, so no test reaches a real API."""

import asyncio
from collections.abc import Callable, Iterator
from datetime import date

import httpx2
import pytest

from domain.claims import assemble_claims, holidays_text
from domain.timeline import plan_schedule
from tools import public_holidays
from tools.public_holidays import national_holidays

# The holiday API's answer shape, as the live API returned it (two of Germany's 2027 entries,
# one national and one regional).
NATIONAL_NEW_YEAR = {
    "date": "2027-01-01", "localName": "Neujahr", "name": "New Year's Day", "countryCode": "DE",
    "fixed": False, "global": True, "counties": None, "launchYear": None, "types": ["Public"],
}  # fmt: skip
REGIONAL = NATIONAL_NEW_YEAR | {"date": "2027-01-06", "global": False, "counties": ["DE-BW"]}
CHRISTMAS = NATIONAL_NEW_YEAR | {"date": "2026-12-25", "name": "Christmas Day"}


class FakeApi:
    """Answers each request from a script of (status, json) pairs and records the URLs."""

    def __init__(self, answer: Callable[[httpx2.Request], tuple[int, object]]) -> None:
        self.answer = answer
        self.urls: list[str] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.urls.append(str(request.url))
        status, body = self.answer(request)
        return httpx2.Response(status, json=body)


@pytest.fixture
def tools_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[FakeApi], FakeApi]]:
    monkeypatch.setenv("PUBLIC_TOOLS", "on")

    def install(api: FakeApi) -> FakeApi:
        public_holidays.use_transport(httpx2.MockTransport(api))
        return api

    yield install
    public_holidays.use_transport(None)


def by_year(request: httpx2.Request) -> tuple[int, object]:
    year = request.url.path.split("/")[-2]
    return 200, [CHRISTMAS] if year == "2026" else [NATIONAL_NEW_YEAR, REGIONAL]


def lookup(country: str, start: date, end: date) -> public_holidays.HolidayLookup:
    return asyncio.run(national_holidays(country, start, end))


# --- Sources: the API, then the library, then none ---


def test_the_api_answers_with_national_holidays_only(tools_on) -> None:  # noqa: ANN001
    api = tools_on(FakeApi(by_year))
    found = lookup("DE", date(2026, 12, 7), date(2027, 2, 1))
    assert found.source == "api"
    assert found.dates == (date(2026, 12, 25), date(2027, 1, 1))  # the regional day is left out
    assert [u.rsplit("/", 2)[-2] for u in api.urls] == ["2026", "2027"]  # one call per year


def test_a_failed_call_is_retried_once(tools_on) -> None:  # noqa: ANN001
    calls = iter([(500, {}), (200, [NATIONAL_NEW_YEAR])])
    api = tools_on(FakeApi(lambda _: next(calls)))
    found = lookup("DE", date(2027, 1, 1), date(2027, 1, 31))
    assert (found.source, len(api.urls)) == ("api", 2)


def test_the_api_failing_falls_back_to_the_library(tools_on) -> None:  # noqa: ANN001
    api = tools_on(FakeApi(lambda _: (503, {})))
    found = lookup("DE", date(2026, 12, 7), date(2027, 2, 1))
    assert found.source == "library"
    assert date(2026, 12, 25) in found.dates and date(2027, 1, 1) in found.dates
    assert len(api.urls) == 4  # each year tried and retried, then the library


def test_a_country_the_api_does_not_cover_uses_the_library(tools_on) -> None:  # noqa: ANN001
    api = tools_on(FakeApi(by_year))
    found = lookup("PK", date(2027, 1, 1), date(2027, 12, 31))
    assert found.source == "library" and found.dates
    assert api.urls == []  # never asked


def test_nothing_available_means_not_checked(tools_on, monkeypatch) -> None:  # noqa: ANN001
    tools_on(FakeApi(lambda _: (500, {})))
    monkeypatch.setattr(public_holidays, "from_library", lambda country, years: None)
    found = lookup("DE", date(2027, 1, 1), date(2027, 1, 31))
    assert (found.source, found.checked, found.dates) == ("none", False, ())
    assert found.tool_result() == {"holidays": [], "source": "none", "note": "no source answered"}


def test_public_tools_off_runs_nothing() -> None:
    found = lookup("DE", date(2027, 1, 1), date(2027, 1, 31))
    assert (found.source, found.note) == ("none", "public tools are off")


# --- The dates skip weekends and the holidays, and stay whole working days ---


def test_the_schedule_skips_weekends_and_holidays_with_the_same_working_days() -> None:
    holidays = (date(2026, 12, 25), date(2027, 1, 1))
    plain = plan_schedule(date(2026, 12, 7), [(1, 10), (2, 10)])
    checked = plan_schedule(date(2026, 12, 7), [(1, 10), (2, 10)], holidays, checked=True)
    assert [p.working_days for p in checked.phases] == [p.working_days for p in plain.phases]
    assert plain.go_live == date(2027, 1, 4)
    assert checked.go_live == date(2027, 1, 6)  # two weekday holidays later
    assert checked.holidays == list(holidays) and checked.holidays_checked
    for phase in checked.phases:
        for day in (phase.start, phase.end):
            assert day.weekday() < 5 and day not in holidays


def test_checked_with_no_holiday_in_the_period_still_counts_as_checked() -> None:
    schedule = plan_schedule(date(2027, 3, 1), [(1, 10)], (), checked=True)
    assert schedule.holidays_checked and schedule.holidays == []
    schedule = schedule.model_copy(update={"holidays_country": "Germany"})
    assert holidays_text(schedule) == (
        "Dates skip weekends and national public holidays in Germany; none fall in this period."
    )


def test_the_to_confirm_line_becomes_a_locked_statement_when_checked() -> None:
    from domain.claims import HOLIDAYS_NOT_CHECKED

    holidays = (date(2026, 12, 25), date(2027, 1, 1))
    checked = plan_schedule(date(2026, 12, 7), [(1, 20)], holidays, checked=True).model_copy(
        update={"holidays_country": "Germany"}
    )
    claims = assemble_claims([], None, checked, None)
    texts = {c.text: c for c in claims}
    line = (
        "Dates skip weekends and national public holidays in Germany: "
        "Fri Dec 25, 2026 and Fri Jan 1, 2027."
    )
    assert line in texts and texts[line].origin == "calculated" and texts[line].locked
    assert not any(HOLIDAYS_NOT_CHECKED in c.text for c in claims)
    unchecked = plan_schedule(date(2026, 12, 7), [(1, 20)])
    assert any(HOLIDAYS_NOT_CHECKED in c.text for c in assemble_claims([], None, unchecked, None))


def test_the_go_live_note_says_holidays_were_skipped() -> None:
    from domain.report import go_live_number
    from schemas.state import RunState

    checked = plan_schedule(date(2026, 12, 7), [(1, 20)], (date(2026, 12, 25),), checked=True)
    run = RunState(run_id="r", mode="full", brief="b", schedule=checked)
    assert go_live_number(run).note == "Weekends and national public holidays skipped"
    run = run.model_copy(update={"schedule": plan_schedule(date(2026, 12, 7), [(1, 20)])})
    assert go_live_number(run).note == "Weekends skipped; public holidays not checked yet"


def test_a_slow_api_is_cut_off_by_the_budget_and_the_library_answers(
    tools_on: Callable[[FakeApi], FakeApi], monkeypatch: pytest.MonkeyPatch
) -> None:
    import config

    async def slow(request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(0.5)
        return httpx2.Response(200, json=[NATIONAL_NEW_YEAR])

    monkeypatch.setattr(config, "PUBLIC_TOOL_BUDGET_S", 0.05)
    public_holidays.use_transport(httpx2.MockTransport(slow))
    found = lookup("DE", date(2027, 1, 1), date(2027, 1, 31))
    assert found.source == "library" and found.dates == (date(2027, 1, 1),)
