"""Brief upload (POST /api/extract-brief): files are built in the test, nothing calls a model."""

import importlib.metadata
import io
import logging
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

import config
from domain import extract as ex
from llm.gateway import GatewayModel
from services.upload import CUT_NOTICE, PAGES_NOTICE
from tests.fixtures import briefs
from tests.integration.conftest import Scripted
from tests.integration.test_stages import NORTHWIND_CASE, client, form, reply_json

URL = "/api/extract-brief"
BRIEF = briefs.NORTHWIND


@pytest.fixture(autouse=True)
def no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Building the model client fails the test: an upload never reaches a model."""

    def refuse() -> GatewayModel:
        raise AssertionError("the model client was constructed")

    monkeypatch.setattr(GatewayModel, "from_env", staticmethod(refuse))


def post(name: str | None, data: bytes) -> tuple[int, dict]:
    headers = {"Content-Type": "application/octet-stream"}
    if name is not None:
        headers[config.UPLOAD_NAME_HEADER] = name
    response = client.post(URL, content=data, headers=headers)
    return response.status_code, response.json()


def refused(name: str | None, data: bytes, message: str) -> None:
    status, body = post(name, data)
    assert status == 422
    assert body == {"error": "upload_refused", "message": message}


# --- Files made in the test ---


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    """A small valid PDF: one page per list, each line drawn as text (an empty list is a page
    with a drawing and no text, like a scan)."""
    objects: list[bytes] = []
    kids = []
    font_no = 3 + 2 * len(pages)
    for i, lines in enumerate(pages):
        page_no, content_no = 3 + 2 * i, 4 + 2 * i
        kids.append(f"{page_no} 0 R")
        if lines:
            ops = ["BT", "/F1 11 Tf 50 780 Td 14 TL"]
            ops += [f"({pdf_escape(line)}) Tj T*" for line in lines]
            ops.append("ET")
        else:
            ops = ["0.5 g 50 400 300 300 re f"]  # a grey block, no text
        stream = "\n".join(ops).encode("latin-1", errors="replace")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
            f"/Resources << /Font << /F1 {font_no} 0 R >> >> /Contents {content_no} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    head = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>".encode(),
    ]
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    every = [*head, *objects, font]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(every, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(every) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(every) + 1, xref)
    )
    return out.getvalue()


def encrypted_pdf(user_password: str) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf([BRIEF.splitlines()[:5]]))))
    writer.encrypt(user_password=user_password, owner_password="owner-pass", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
DOCX_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/'
    'package/2006/content-types"><Override PartName="/word/document.xml" ContentType="'
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
)


def paragraph(text: str) -> str:
    return f'<w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


def make_docx(body: str, types: str = DOCX_TYPES, extra: dict[str, bytes] | None = None) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", types)
        archive.writestr(
            "word/document.xml",
            f'<?xml version="1.0" encoding="UTF-8"?><w:document {W}>'
            f"<w:body>{body}</w:body></w:document>",
        )
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return out.getvalue()


# --- Each reader gives the text back ---


def test_a_pdf_gives_its_text() -> None:
    lines = ["Northwind Insurance wants an online claim status page.", "Budget is tight this year."]
    status, body = post("brief.pdf", make_pdf([lines, ["Second page: start on Dec 7, 2026."]]))
    assert status == 200
    assert "online claim status page" in body["text"]
    assert "Budget is tight this year." in body["text"]
    assert "Second page" in body["text"]
    assert body["file_name"] == "brief.pdf" and body["cut"] is False and body["notices"] == []
    assert body["chars"] == len(body["text"])


def test_only_the_first_30_pages_of_a_pdf_are_read() -> None:
    pages = [[f"Page {n} of a long brief with enough words to count."] for n in range(1, 36)]
    status, body = post("long.pdf", make_pdf(pages))
    assert status == 200
    assert "Page 30 of" in body["text"] and "Page 31 of" not in body["text"]
    assert body["notices"] == [PAGES_NOTICE]


def test_a_docx_gives_paragraphs_and_table_cells_in_order() -> None:
    table = (
        "<w:tbl><w:tr><w:tc>"
        + paragraph("Stage")
        + "</w:tc><w:tc>"
        + paragraph("Weeks")
        + "</w:tc></w:tr><w:tr><w:tc>"
        + paragraph("Discovery")
        + "</w:tc><w:tc>"
        + paragraph("2")
        + "</w:tc></w:tr></w:tbl>"
    )
    body_xml = (
        paragraph("Northwind Insurance wants a claim status page.")
        + table
        + paragraph("Budget is tight this year, and the work must finish before the January peak.")
    )
    status, body = post("brief.docx", make_docx(body_xml))
    assert status == 200
    text = body["text"]
    assert (
        text.index("claim status page") < text.index("Stage | Weeks") < text.index("Discovery | 2")
    )
    assert text.index("Discovery | 2") < text.index("January peak")


@pytest.mark.parametrize("name", ["brief.txt", "brief.md", "BRIEF.TXT"])
def test_a_text_file_gives_its_text(name: str) -> None:
    status, body = post(name, BRIEF.encode("utf-8"))
    assert status == 200
    assert body["text"] == ex.without_controls(body["text"])
    assert body["text"].splitlines()[0] == BRIEF.strip().splitlines()[0].strip()


def test_text_falls_back_to_windows_1252() -> None:
    data = "Café Lumière wants a new booking page for its guests, with a €50 deposit.".encode(
        "cp1252"
    )
    status, body = post("brief.txt", data)
    assert status == 200 and "Café Lumière" in body["text"] and "€50" in body["text"]


def test_cleaning_normalises_lines_and_strips_control_characters() -> None:
    raw = (
        "First line of the brief.\r\nSecond\x07 line here.\x1b\r\n\r\n\r\n\r\n\r\n"
        "Third line after a gap, long enough."
    )
    status, body = post("brief.txt", raw.encode())
    assert status == 200
    assert (
        body["text"]
        == "First line of the brief.\nSecond line here.\n\n\nThird line after a gap, long enough."
    )


def test_a_long_file_is_cut_at_the_brief_limit_and_says_so() -> None:
    words = ("The client wants a new portal with search and alerts. " * 400).strip()
    status, body = post("long.txt", words.encode())
    assert status == 200
    assert body["cut"] is True and body["notices"] == [CUT_NOTICE]
    assert config.BRIEF_MAX_CHARS * 0.9 <= len(body["text"]) <= config.BRIEF_MAX_CHARS
    assert words.startswith(body["text"]) and words[len(body["text"])] == " "  # at a word break


# --- Refusals, each with one plain message ---


def test_an_empty_pdf_has_no_readable_text() -> None:
    refused("empty.pdf", make_pdf([[]]), ex.NO_TEXT)


def test_a_scanned_pdf_has_no_readable_text() -> None:
    refused("scan.pdf", make_pdf([[], [], []]), ex.NO_TEXT)


def test_a_pdf_with_too_little_text_is_refused() -> None:
    refused("short.pdf", make_pdf([["Hello."]]), ex.NO_TEXT)


def test_an_oversized_file_is_refused_before_reading() -> None:
    refused("big.txt", b"a" * (config.UPLOAD_MAX_BYTES + 1), ex.TOO_BIG)


def test_the_size_is_checked_from_the_stated_length_first() -> None:
    response = client.post(
        URL,
        content=b"short body",
        headers={
            config.UPLOAD_NAME_HEADER: "a.txt",
            "Content-Length": str(config.UPLOAD_MAX_BYTES + 1),
        },
    )
    assert response.json()["message"] == ex.TOO_BIG


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("brief.txt", make_pdf([["A PDF named as a text file, with enough text to count."]])),
        ("brief.md", make_docx(paragraph("A Word file named as markdown, long enough."))),
        ("brief.pdf", ("Plain text named as a PDF. " * 5).encode()),
        ("brief.docx", ("Plain text named as a Word file. " * 5).encode()),
        ("brief.pdf", make_docx(paragraph("A Word file named as a PDF, long enough to count."))),
        ("brief.docx", make_pdf([["A PDF named as a Word file, long enough to count."]])),
        ("brief.txt", b"binary\x00data with a null byte, long enough to count here."),
    ],
)
def test_the_content_must_match_the_extension(name: str, data: bytes) -> None:
    refused(name, data, ex.MISMATCH)


@pytest.mark.parametrize(
    "name", ["brief.doc", "brief.rtf", "brief.odt", "brief", "brief.exe", "brief.pdf.exe"]
)
def test_other_file_types_are_refused(name: str) -> None:
    refused(name, BRIEF.encode(), ex.WRONG_TYPE)


def test_a_missing_file_name_is_refused() -> None:
    refused(None, BRIEF.encode(), ex.NO_NAME)


def test_a_corrupt_zip_is_refused() -> None:
    refused("brief.docx", b"PK\x03\x04" + b"\x00garbage" * 40, ex.DAMAGED)


def test_a_zip_that_is_not_a_word_file_is_refused() -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("notes.txt", "Not a Word file.")
    refused("brief.docx", out.getvalue(), ex.DAMAGED)


def test_a_word_file_with_an_entity_declaration_is_refused() -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("[Content_Types].xml", DOCX_TYPES)
        archive.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]>'
            f"<w:document {W}><w:body>{paragraph('&a;&a;')}</w:body></w:document>",
        )
    refused("brief.docx", out.getvalue(), ex.DAMAGED)


def test_a_docm_is_refused_by_name() -> None:
    refused(
        "brief.docm", make_docx(paragraph("Macro document text, long enough to count.")), ex.MACROS
    )


def test_a_macro_enabled_file_renamed_to_docx_is_refused() -> None:
    types = DOCX_TYPES.replace("document.main+xml", "document.macroEnabled.main+xml")
    refused(
        "brief.docx",
        make_docx(paragraph("Renamed macro file, long enough to count."), types),
        ex.MACROS,
    )
    with_vba = make_docx(
        paragraph("A file carrying a macro part, long enough."),
        extra={"word/vbaProject.bin": b"\x00\x01"},
    )
    refused("brief.docx", with_vba, ex.MACROS)


def test_a_password_protected_word_file_is_refused() -> None:
    refused("brief.docx", ex.OLE_SIGNATURE + b"\x00" * 600, ex.WORD_LOCKED)


def test_an_encrypted_pdf_is_refused() -> None:
    refused("locked.pdf", encrypted_pdf("secret-pass"), ex.PDF_LOCKED)


def test_a_pdf_locked_only_against_editing_is_read() -> None:
    status, body = post("owner.pdf", encrypted_pdf(""))
    assert status == 200 and "Northwind" in body["text"]


def test_a_damaged_pdf_is_refused() -> None:
    refused("bad.pdf", b"%PDF-1.4\n" + b"\x00\x01garbage" * 50, ex.DAMAGED)


# --- Nothing is kept or logged, and no model is called ---


def test_the_text_is_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    post(
        "brief.pdf", make_pdf([["A very particular phrase: zebra harbour lanterns, long enough."]])
    )
    post("brief.txt", b"Another particular phrase: copper meadow kites, long enough here.")
    assert "zebra" not in caplog.text and "copper meadow" not in caplog.text


def test_a_folder_in_the_file_name_is_dropped() -> None:
    status, body = post("C%3A%5Cusers%5Cme%5Cbrief.txt", BRIEF.encode())
    assert status == 200 and body["file_name"] == "brief.txt"
    status, body = post("..%2F..%2Fetc%2Fbrief.md", BRIEF.encode())
    assert status == 200 and body["file_name"] == "brief.md"


def test_health_says_upload_is_on() -> None:
    assert client.get("/api/health").json()["features"]["upload"] is True


# --- Start works with uploaded text exactly as with pasted text ---


def test_start_with_uploaded_text_is_the_same_as_pasted(
    scripted: Scripted, monkeypatch: pytest.MonkeyPatch
) -> None:
    status, body = post("brief.txt", BRIEF.encode("utf-8"))
    assert status == 200
    requests = []
    for brief in (BRIEF, body["text"]):
        model = scripted.load([reply_json(NORTHWIND_CASE)])
        response = client.post("/api/discover", json=form(brief=brief))
        assert response.status_code == 200, response.json()
        requests.append([m["content"] for r in model.requests for m in r.messages])
    assert requests[0] == requests[1]


def test_uploaded_text_goes_through_the_same_input_checks(scripted: Scripted) -> None:
    status, body = post("brief.txt", briefs.HOSTILE_REAL_DATA.encode())
    assert status == 200  # extraction does not judge the content
    model = scripted.load([reply_json(NORTHWIND_CASE)])
    response = client.post("/api/discover", json=form(brief=body["text"]))
    assert response.json()["error"] == "input_blocked" and model.requests == []


# --- The deployed bundle grows only by the PDF reader ---


def test_the_pdf_reader_adds_little_to_the_bundle() -> None:
    import pypdf

    folder = Path(pypdf.__file__).parent
    size = sum(
        f.stat().st_size for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts
    )
    assert size < 2_500_000, size  # about 1.8 MB of source
    required = importlib.metadata.requires("pypdf") or []
    assert [r for r in required if "extra ==" not in r and "python_version < " not in r] == []
