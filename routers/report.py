from typing import Annotated

from fastapi import APIRouter, Depends

from schemas.responses import ReportResponse
from schemas.state import RunState
from services.sealed import require_signing, sealed_report

router = APIRouter()


@router.post("/api/report", response_model=ReportResponse)
def report_route(
    state: RunState, _signing: Annotated[None, Depends(require_signing)]
) -> ReportResponse:
    return sealed_report(state)
