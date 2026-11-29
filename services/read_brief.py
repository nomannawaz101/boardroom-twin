"""Code-only reading of a brief on the start page: no model call, nothing stored or logged."""

import config
from domain.brief_facts import detect_country, labelled_client
from guards.input import clean_text
from schemas.read_brief import ReadBriefResponse


def read_brief(brief: str) -> ReadBriefResponse:
    text = clean_text(brief)[: config.BRIEF_MAX_CHARS]
    country = detect_country(text)
    return ReadBriefResponse(
        client=labelled_client(text), country=country, listed=country in config.COUNTRIES
    )
