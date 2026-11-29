from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from config import RunMode
from llm.client import Runtime
from schemas.requests import DiscoverRequest
from schemas.responses import DiscoverResponse
from services.runtime import current_mode, make_runtime, require_live, today
from services.sealed import require_signing, sealed_discover

router = APIRouter()


@router.post("/api/discover", response_model=DiscoverResponse)
async def discover_route(
    body: DiscoverRequest,
    _signing: Annotated[None, Depends(require_signing)],
    _live: Annotated[None, Depends(require_live)],
    runtime: Annotated[Runtime, Depends(make_runtime)],
    mode: Annotated[RunMode, Depends(current_mode)],
    day: Annotated[date, Depends(today)],
) -> DiscoverResponse:
    return await sealed_discover(body, runtime, mode, day)
