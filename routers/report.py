from fastapi import APIRouter

from schemas.responses import ReportResponse
from schemas.state import RunState
from services.sealed import sealed_report

router = APIRouter()


@router.post("/api/report", response_model=ReportResponse)
def report_route(state: RunState) -> ReportResponse:
    return sealed_report(state)
