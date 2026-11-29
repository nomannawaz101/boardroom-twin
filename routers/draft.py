from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from llm.client import Runtime
from schemas.responses import DraftResponse
from schemas.state import RunState
from services.runtime import make_runtime, require_live, today
from services.sealed import require_signing, sealed_draft

router = APIRouter()


@router.post("/api/draft", response_model=DraftResponse)
async def draft_route(
    state: RunState,
    _signing: Annotated[None, Depends(require_signing)],
    _live: Annotated[None, Depends(require_live)],
    runtime: Annotated[Runtime, Depends(make_runtime)],
    day: Annotated[date, Depends(today)],
) -> DraftResponse:
    return await sealed_draft(state, runtime, day)
