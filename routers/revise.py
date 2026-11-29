from typing import Annotated

from fastapi import APIRouter, Depends

from llm.client import Runtime
from schemas.requests import RevisionRequest
from schemas.responses import RevisionResponse
from services.runtime import make_runtime, require_live
from services.sealed import require_signing, sealed_revise

router = APIRouter()


@router.post("/api/revise", response_model=RevisionResponse)
async def revise_route(
    body: RevisionRequest,
    _signing: Annotated[None, Depends(require_signing)],
    _live: Annotated[None, Depends(require_live)],
    runtime: Annotated[Runtime, Depends(make_runtime)],
) -> RevisionResponse:
    return await sealed_revise(body.state, body.round_no, runtime)
