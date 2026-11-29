from typing import Any

from fastapi import APIRouter

from services.sample import sample

router = APIRouter()


@router.get("/api/sample")
def sample_route() -> dict[str, Any]:
    """The recorded sample run, stage by stage. No model call, no cost."""
    return sample()
