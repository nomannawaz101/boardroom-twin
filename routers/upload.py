from pathlib import PurePosixPath, PureWindowsPath
from urllib.parse import unquote

from fastapi import APIRouter, Request

import config
from domain.errors import UploadRefused
from domain.extract import TOO_BIG
from schemas.upload import ExtractResponse
from services.upload import extract_brief

router = APIRouter()


def file_name(header: str | None) -> str:
    """The file's own name from the header (percent-encoded by the page), without any folder."""
    name = unquote(header or "").strip()
    name = PureWindowsPath(PurePosixPath(name).name).name
    return name[: config.UPLOAD_NAME_MAX_CHARS]


async def limited_body(request: Request) -> bytes:
    """The body, refused as soon as it passes the limit: a stated size first, before reading,
    then while reading in case the size was not stated."""
    stated = request.headers.get("content-length", "")
    if stated.isdigit() and int(stated) > config.UPLOAD_MAX_BYTES:
        raise UploadRefused(TOO_BIG)
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > config.UPLOAD_MAX_BYTES:
            raise UploadRefused(TOO_BIG)
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/api/extract-brief", response_model=ExtractResponse)
async def extract_brief_route(request: Request) -> ExtractResponse:
    """A brief file's bytes in the body and its name in a header; plain text back."""
    name = file_name(request.headers.get(config.UPLOAD_NAME_HEADER))
    data = await limited_body(request)
    return extract_brief(name, data)
