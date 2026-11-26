from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

from app.core.errors import AppError
from app.pdf._pdfium import PDFIUM_LOCK


def inspect_pdf(path: Path, max_pages: int) -> int:
    """Return the page count, or raise AppError if the file can't be accepted."""
    with path.open("rb") as f:
        head = f.read(1024)
    if b"%PDF-" not in head:
        raise AppError(415, "not_a_pdf", "That file isn't a PDF.")

    with PDFIUM_LOCK:
        try:
            document = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as exc:
            if exc.err_code == pdfium_raw.FPDF_ERR_PASSWORD:
                raise AppError(
                    422,
                    "encrypted_pdf",
                    "This PDF is password-protected. Remove the password and upload it again.",
                ) from exc
            raise AppError(
                422, "unreadable_pdf", "This PDF couldn't be read. It may be damaged."
            ) from exc
        try:
            pages = len(document)
        finally:
            document.close()

    if pages == 0:
        raise AppError(422, "empty_pdf", "This PDF has no pages.")
    if pages > max_pages:
        raise AppError(
            422,
            "too_many_pages",
            f"PDFs can have at most {max_pages} pages; this one has {pages}.",
        )
    return pages
