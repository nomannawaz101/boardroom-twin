from fastapi import APIRouter

from schemas.read_brief import ReadBriefRequest, ReadBriefResponse
from services.read_brief import read_brief

router = APIRouter()


@router.post("/api/read-brief", response_model=ReadBriefResponse)
def read_brief_route(body: ReadBriefRequest) -> ReadBriefResponse:
    """The client and country the brief names, read by code for the start page."""
    return read_brief(body.brief)
