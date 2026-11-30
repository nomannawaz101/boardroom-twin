from typing import Annotated, Any

from fastapi import APIRouter, Query

from schemas.samples import SamplesResponse
from services.sample import sample, sample_cards

router = APIRouter()


@router.get("/api/samples")
def samples_route() -> SamplesResponse:
    """The recorded sample runs a visitor can choose from: titles and stories, no run bodies."""
    return SamplesResponse(samples=sample_cards())


@router.get("/api/sample")
def sample_route(sample_id: Annotated[str | None, Query(alias="id")] = None) -> dict[str, Any]:
    """A recorded sample run, stage by stage. No model call, no cost."""
    return sample(sample_id)
