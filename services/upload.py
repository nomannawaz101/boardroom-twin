"""Brief upload: file bytes in, cleaned plain text out. No model call, nothing stored, and the
text is never logged. The brief box then goes through the same checks as pasted text."""

import config
from domain.brief_facts import labelled_client
from domain.errors import UploadRefused
from domain.extract import (
    NO_NAME,
    NO_TEXT,
    TOO_BIG,
    cut_to_limit,
    extract,
    without_controls,
)
from guards.input import clean_text
from schemas.upload import ExtractResponse

CUT_NOTICE = "The file was longer than the brief limit; the first part was used."
PAGES_NOTICE = f"Only the first {config.UPLOAD_PDF_MAX_PAGES} pages of the PDF were read."


def extract_brief(name: str, data: bytes) -> ExtractResponse:
    if not name:
        raise UploadRefused(NO_NAME)
    if len(data) > config.UPLOAD_MAX_BYTES:
        raise UploadRefused(TOO_BIG)
    raw, more_pages = extract(name, data)
    text = clean_text(without_controls(raw))
    if len(text) < config.UPLOAD_MIN_TEXT_CHARS:
        raise UploadRefused(NO_TEXT)
    text, cut = cut_to_limit(text, config.BRIEF_MAX_CHARS)
    notices = [*([PAGES_NOTICE] if more_pages else []), *([CUT_NOTICE] if cut else [])]
    return ExtractResponse(
        file_name=name,
        text=text,
        chars=len(text),
        cut=cut,
        notices=notices,
        client=labelled_client(text),
    )
