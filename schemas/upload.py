from pydantic import BaseModel


class ExtractResponse(BaseModel):
    """The plain text of an uploaded brief, for the brief box. Nothing is kept on the server."""

    file_name: str
    text: str
    chars: int
    cut: bool  # longer than the brief limit: only the first part is in `text`
    notices: list[str] = []  # plain lines for the page (cut, pages not read)
    client: str = ""  # a labelled client line found in the text ("Client: X"), else empty
