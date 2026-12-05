"""Text extraction per supported file type. Raises ParseError with a message meant to be shown
to the uploader (not an internal stack trace) on malformed or unsafe input.
"""

import csv
import io

import docx
from bs4 import BeautifulSoup
from pypdf import PdfReader
from pypdf.errors import PdfReadError

SUPPORTED_MIME_TYPES = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
    "text/markdown": "md",
    "text/csv": "csv",
    "text/html": "html",
}

MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB — documented limit, not "unlimited"


class ParseError(Exception):
    pass


def extract_text(data: bytes, mime_type: str) -> str:
    kind = SUPPORTED_MIME_TYPES.get(mime_type)
    if kind is None:
        raise ParseError(f"Unsupported file type: {mime_type}")

    if kind == "pdf":
        return _extract_pdf(data)
    if kind == "docx":
        return _extract_docx(data)
    if kind == "csv":
        return _extract_csv(data)
    if kind == "html":
        return _extract_html(data)
    return _extract_plain_text(data)


def _extract_pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
    except PdfReadError as exc:
        raise ParseError(f"Could not read PDF: {exc}") from exc
    if reader.is_encrypted:
        raise ParseError("This PDF is password-protected and cannot be processed.")

    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception as exc:  # pypdf can raise various parser errors per-page
            raise ParseError(f"Could not extract text from PDF: {exc}") from exc
    text = "\n\n".join(pages).strip()
    if not text:
        raise ParseError(
            "No extractable text found. This may be a scanned/image-only PDF — OCR is not yet implemented."
        )
    return text


def _extract_docx(data: bytes) -> str:
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ParseError(f"Could not read DOCX: {exc}") from exc

    parts = []
    for para in document.paragraphs:
        if para.text.strip():
            parts.append(para.text)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    text = "\n\n".join(parts).strip()
    if not text:
        raise ParseError("No extractable text found in this document.")
    return text


def _extract_csv(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ParseError(f"CSV must be UTF-8 encoded: {exc}") from exc

    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        raise ParseError("CSV file is empty.")
    header, *body = rows
    lines = [" | ".join(header)]
    for row in body:
        lines.append(" | ".join(row))
    return "\n".join(lines)


def _extract_html(data: bytes) -> str:
    try:
        text = data.decode("utf-8", errors="replace")
    except UnicodeDecodeError as exc:
        raise ParseError(f"Could not decode HTML: {exc}") from exc

    soup = BeautifulSoup(text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()

    # Prefer <main>/<article> when present — avoids pulling in nav/sidebar boilerplate that a
    # bare body.get_text() would include.
    main = soup.find("main") or soup.find("article") or soup.body or soup
    lines = [line.strip() for line in main.get_text("\n").splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    if not cleaned:
        raise ParseError("No extractable text found on this page.")
    return cleaned


def _extract_plain_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(f"File must be UTF-8 encoded: {exc}") from exc
    if not text.strip():
        raise ParseError("File is empty.")
    return text
