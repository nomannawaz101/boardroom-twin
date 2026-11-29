from pydantic import BaseModel


class PhaseEffort(BaseModel):
    no: int
    engineers: int
    weeks: float


class PhaseCost(BaseModel):
    no: int
    engineers: int
    days: float
    rate: float
    cost: float


class CurrencyReference(BaseModel):
    """The total in the client's currency, for reference only: rounded by code from a public
    reference rate on a date."""

    currency: str
    amount: float
    rate: float
    date: str
    source: str


class CostEstimate(BaseModel):
    phases: list[PhaseCost]
    engineer_days: float
    total: float
    currency: str
    reference: CurrencyReference | None = None  # the client's currency, when it differs
