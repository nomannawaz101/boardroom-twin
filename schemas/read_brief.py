from pydantic import BaseModel


class ReadBriefRequest(BaseModel):
    brief: str


class ReadBriefResponse(BaseModel):
    """What code reads from a brief before any stage: a labelled client line and the first
    country named. No model is called and nothing is kept."""

    client: str = ""
    country: str = ""
    listed: bool = False  # the country is one of the form's countries
