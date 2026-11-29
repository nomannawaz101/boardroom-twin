from typing import Annotated

from fastapi import APIRouter, Depends

from llm.client import Runtime
from schemas.requests import SeatRetryRequest
from schemas.responses import BoardResponse
from schemas.state import RunState
from services.runtime import make_runtime, require_live
from services.sealed import require_signing, sealed_board, sealed_retry_seat

router = APIRouter()


@router.post("/api/board", response_model=BoardResponse)
async def board_route(
    state: RunState,
    _signing: Annotated[None, Depends(require_signing)],
    _live: Annotated[None, Depends(require_live)],
    runtime: Annotated[Runtime, Depends(make_runtime)],
) -> BoardResponse:
    return await sealed_board(state, runtime)


@router.post("/api/board/retry", response_model=BoardResponse)
async def board_retry_route(
    body: SeatRetryRequest,
    _signing: Annotated[None, Depends(require_signing)],
    _live: Annotated[None, Depends(require_live)],
    runtime: Annotated[Runtime, Depends(make_runtime)],
) -> BoardResponse:
    return await sealed_retry_seat(body.state, body.seat_id, runtime)
