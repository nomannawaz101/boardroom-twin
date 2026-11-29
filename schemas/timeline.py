from datetime import date
from typing import Literal

from pydantic import BaseModel


class PhaseDates(BaseModel):
    no: int
    start: date
    end: date
    working_days: int


class Schedule(BaseModel):
    """Dates built by code from working days, skipping weekends and, when a source answered,
    the national public holidays of the client's country."""

    start: date
    go_live: date
    phases: list[PhaseDates]
    holidays_checked: bool = False
    holidays: list[date] = []  # national public holidays skipped between start and go-live
    holidays_country: str = ""  # the country they belong to, as the client named it
    holidays_source: Literal["api", "library", "none"] = "none"
