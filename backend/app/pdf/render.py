from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium

from app.pdf._pdfium import PDFIUM_LOCK

FULL_EDGE = 1280
THUMB_EDGE = 320


@dataclass(frozen=True)
class RenderResult:
    number: int
    ok: bool
    error: str | None = None


def _render_page(document: pdfium.PdfDocument, index: int):
    """Render one page to an independent PIL image; every pdfium object is closed on return."""
    with PDFIUM_LOCK:
        page = document[index]
        try:
            width, height = page.get_size()
            bitmap = page.render(scale=FULL_EDGE / max(width, height))
            try:
                return bitmap.to_pil().copy()
            finally:
                bitmap.close()
        finally:
            page.close()


def render_pages(path: Path, out_dir: Path) -> Iterator[RenderResult]:
    """Write ``{n:03d}.png`` and ``{n:03d}-thumb.png`` per page; one bad page doesn't stop the rest.

    pdfium is only touched while holding PDFIUM_LOCK; PNG encoding and file writes happen outside it.
    """
    with PDFIUM_LOCK:
        document = pdfium.PdfDocument(path)
        count = len(document)
    try:
        for index in range(count):
            number = index + 1
            full_path = out_dir / f"{number:03d}.png"
            thumb_path = out_dir / f"{number:03d}-thumb.png"
            try:
                image = _render_page(document, index)
                thumb = image.copy()
                thumb.thumbnail((THUMB_EDGE, THUMB_EDGE))
                image.save(full_path)
                thumb.save(thumb_path)
                yield RenderResult(number, True)
            except Exception as exc:  # noqa: BLE001 - report the failure, keep rendering
                full_path.unlink(missing_ok=True)
                thumb_path.unlink(missing_ok=True)
                yield RenderResult(number, False, str(exc))
    finally:
        with PDFIUM_LOCK:
            document.close()
