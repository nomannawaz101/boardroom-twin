"""Plain text from an uploaded brief: PDF (pypdf, text only, no OCR), Word .docx (standard
library zip and XML) and text files. Pure code: bytes in, text out, nothing stored or logged.

Every refusal is an UploadRefused with a fixed plain message; file content never appears in
a message.
"""

import io
import logging
import re
import zipfile
from xml.etree import ElementTree

import config
from domain.errors import UploadRefused

PDF_SIGNATURE = b"%PDF-"
ZIP_SIGNATURE = b"PK\x03\x04"
OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # old .doc, and password-protected Word

NO_NAME = "Please choose a file to upload."
TOO_BIG = "This file is larger than 3 MB. Please use a smaller file or paste the brief instead."
WRONG_TYPE = "This file type is not supported. Please upload a PDF, Word (.docx) or text file."
MISMATCH = (
    "This file's content does not match its type. Please check the file or paste the brief instead."
)
NO_TEXT = "This file has no readable text. Please paste the brief instead."
PDF_LOCKED = "This PDF is password-protected. Please paste the brief instead."
WORD_LOCKED = "This Word file is password-protected. Please paste the brief instead."
MACROS = (
    "Word files with macros (.docm) are not accepted. Save it as .docx or paste the brief instead."
)
DAMAGED = "This file could not be read. It may be damaged. Please paste the brief instead."

WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DOCUMENT_PART = "word/document.xml"
CONTENT_TYPES_PART = "[Content_Types].xml"
MACRO_MARKERS = (b"macroEnabled", b"vbaProject")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# pypdf reports structure problems on its own logger; they say nothing about content, and a
# readable file should not fill the server log.
logging.getLogger("pypdf").setLevel(logging.ERROR)


def file_kind(name: str) -> str:
    """The reader for a file name's extension: pdf, docx or text."""
    lowered = name.strip().lower()
    if lowered.endswith(".docm"):
        raise UploadRefused(MACROS)
    for extension, kind in config.UPLOAD_KINDS.items():
        if lowered.endswith(extension):
            return kind
    raise UploadRefused(WRONG_TYPE)


def check_signature(kind: str, data: bytes) -> None:
    """The bytes must agree with the extension, in both directions."""
    if kind == "pdf" and not data.startswith(PDF_SIGNATURE):
        raise UploadRefused(MISMATCH)
    if kind == "docx" and data.startswith(OLE_SIGNATURE):
        raise UploadRefused(WORD_LOCKED)
    if kind == "docx" and not data.startswith(ZIP_SIGNATURE):
        raise UploadRefused(MISMATCH)
    if kind == "text" and (
        data.startswith((PDF_SIGNATURE, ZIP_SIGNATURE, OLE_SIGNATURE)) or b"\x00" in data
    ):
        raise UploadRefused(MISMATCH)


def pdf_text(data: bytes) -> tuple[str, bool]:
    """Text of the first UPLOAD_PDF_MAX_PAGES pages, and whether there were more pages. A
    scanned page has no text: no OCR."""
    from pypdf import PdfReader  # imported here so other uploads never load it
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise UploadRefused(PDF_LOCKED)
        total = len(reader.pages)
        pages = [reader.pages[i] for i in range(min(total, config.UPLOAD_PDF_MAX_PAGES))]
        text = "\n\n".join((page.extract_text() or "") for page in pages)
        return text, total > config.UPLOAD_PDF_MAX_PAGES
    except UploadRefused:
        raise
    except PdfReadError as error:
        message = PDF_LOCKED if "decrypt" in str(error).lower() else DAMAGED
        raise UploadRefused(message) from None
    except Exception:  # noqa: BLE001 - any parser failure is the same plain refusal
        raise UploadRefused(DAMAGED) from None


def paragraph_text(paragraph: ElementTree.Element) -> str:
    parts: list[str] = []
    for node in paragraph.iter():
        if node.tag == f"{WORD_NS}t" and node.text:
            parts.append(node.text)
        elif node.tag == f"{WORD_NS}tab":
            parts.append("\t")
        elif node.tag in (f"{WORD_NS}br", f"{WORD_NS}cr"):
            parts.append("\n")
    return "".join(parts)


def block_lines(parent: ElementTree.Element) -> list[str]:
    """Paragraphs and table rows in document order; content controls are read through."""
    lines: list[str] = []
    for child in parent:
        if child.tag == f"{WORD_NS}p":
            lines.append(paragraph_text(child))
        elif child.tag == f"{WORD_NS}tbl":
            for row in child.iter(f"{WORD_NS}tr"):
                cells = [
                    " ".join(t for t in block_lines(cell) if t.strip())
                    for cell in row.findall(f"{WORD_NS}tc")
                ]
                lines.append(" | ".join(c for c in cells if c))
        elif child.tag in (f"{WORD_NS}sdt", f"{WORD_NS}sdtContent", f"{WORD_NS}customXml"):
            lines.extend(block_lines(child))
    return lines


def docx_text(data: bytes) -> str:
    """Paragraphs and table cells of word/document.xml, in order. Macro-enabled, encrypted
    and damaged files are refused."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            if DOCUMENT_PART not in names:
                raise UploadRefused(DAMAGED)
            if any(n.lower().endswith("vbaproject.bin") for n in names):
                raise UploadRefused(MACROS)
            if CONTENT_TYPES_PART in names:
                types = archive.read(CONTENT_TYPES_PART)
                if any(marker in types for marker in MACRO_MARKERS):
                    raise UploadRefused(MACROS)
            info = archive.getinfo(DOCUMENT_PART)
            if info.flag_bits & 0x1:
                raise UploadRefused(WORD_LOCKED)
            if info.file_size > config.UPLOAD_DOCX_MAX_XML_BYTES:
                raise UploadRefused(DAMAGED)
            xml = archive.read(DOCUMENT_PART)
    except UploadRefused:
        raise
    except Exception:  # noqa: BLE001 - a broken zip is the same plain refusal
        raise UploadRefused(DAMAGED) from None
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:  # no entity tricks in a Word file
        raise UploadRefused(DAMAGED)
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise UploadRefused(DAMAGED) from None
    body = root.find(f"{WORD_NS}body")
    if body is None:
        raise UploadRefused(DAMAGED)
    return "\n".join(block_lines(body))


def plain_text(data: bytes) -> str:
    """UTF-8 (with or without a byte-order mark), else Windows-1252."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def extract(name: str, data: bytes) -> tuple[str, bool]:
    """The raw text of an uploaded file, by extension and signature, and whether a long PDF
    was read only in part."""
    kind = file_kind(name)
    check_signature(kind, data)
    if kind == "pdf":
        return pdf_text(data)
    if kind == "docx":
        return docx_text(data), False
    return plain_text(data), False


def without_controls(text: str) -> str:
    """Control characters out; line breaks and tabs stay."""
    return CONTROL.sub("", text)


def cut_to_limit(text: str, limit: int) -> tuple[str, bool]:
    """At most `limit` characters, ending at a line or word break near the limit when there
    is one. Returns the text and whether it was cut."""
    if len(text) <= limit:
        return text, False
    head = text[:limit]
    floor = int(limit * 0.9)
    for mark in ("\n", " "):
        at = head.rfind(mark)
        if at >= floor:
            return head[:at].rstrip(), True
    return head.rstrip(), True
