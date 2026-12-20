"""PDF resume upload: extract text server-side with pypdf.

pypdf is pure Python (no native build, works the same on Windows and in
the deploy container). Every failure is a plain-language PdfError the
user can act on: wrong file type, too big, corrupt, password-protected,
or a scanned/image PDF with no text layer (paste the text instead).
"""

import io
import re

MAX_PDF_BYTES = 5 * 1024 * 1024  # 5 MB — plenty for a resume
MAX_PDF_PAGES = 30
MIN_EXTRACTED_CHARS = 80  # below this it's effectively a scanned image

ALLOWED_PDF_TYPES = {"application/pdf", "application/x-pdf",
                     "application/octet-stream", ""}


class PdfError(Exception):
    """Plain-language problem the user can act on."""


def extract_pdf_text(data: bytes, filename: str = "",
                     content_type: str = "") -> dict:
    """Validate + extract. Returns text plus a trust-building preview."""
    name = (filename or "").strip()
    if name and not name.lower().endswith(".pdf"):
        raise PdfError(
            "That file isn't a PDF. Upload your resume as a PDF, "
            "or paste the text instead.")
    if (content_type or "").split(";")[0].strip().lower() \
            not in ALLOWED_PDF_TYPES:
        raise PdfError(
            "That upload doesn't look like a PDF. Upload your resume "
            "as a PDF, or paste the text instead.")
    if not data:
        raise PdfError("That PDF was empty. Try uploading it again.")
    if len(data) > MAX_PDF_BYTES:
        raise PdfError(
            "That PDF is larger than 5 MB. Resumes are usually well "
            "under that — export a lighter copy, or paste the text.")
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise PdfError(
            "That file isn't really a PDF, whatever its name says. "
            "Upload a real PDF resume, or paste the text instead.")

    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:  # pragma: no cover - dependency missing
        raise PdfError(
            "PDF reading isn't available on the server right now. "
            "Paste your resume text instead.")

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            # Many resumes carry an empty user password; try that first.
            try:
                unlocked = reader.decrypt("")
            except Exception:
                unlocked = 0
            if not unlocked:
                raise PdfError(
                    "That PDF is password-protected, so MockMate can't "
                    "read it. Remove the password, or paste the text.")
        pages = reader.pages[:MAX_PDF_PAGES]
        raw_pages = []
        for page in pages:
            try:
                raw_pages.append(page.extract_text() or "")
            except Exception:
                raw_pages.append("")
    except PdfError:
        raise
    except PdfReadError:
        raise PdfError(
            "That PDF looks damaged and couldn't be opened. "
            "Export it again, or paste your resume text instead.")
    except Exception:
        raise PdfError(
            "That PDF couldn't be read. Export it again, "
            "or paste your resume text instead.")

    text = "\n".join(raw_pages)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < MIN_EXTRACTED_CHARS:
        raise PdfError(
            "We couldn't find readable text in that PDF — it looks like "
            "a scanned image. Paste your resume text instead, or export "
            "the PDF again from your editor so the text is selectable.")

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return {
        "text": text,
        "filename": name or "resume.pdf",
        "pages": len(pages),
        "word_count": len(text.split()),
        "preview": lines[:6],
    }
