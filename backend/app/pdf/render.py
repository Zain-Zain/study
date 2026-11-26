from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium

FULL_EDGE = 1280
THUMB_EDGE = 320


@dataclass(frozen=True)
class RenderResult:
    number: int
    ok: bool
    error: str | None = None


def render_pages(path: Path, out_dir: Path) -> Iterator[RenderResult]:
    """Write ``{n:03d}.png`` and ``{n:03d}-thumb.png`` per page; one bad page doesn't stop the rest."""
    document = pdfium.PdfDocument(path)
    try:
        for index in range(len(document)):
            number = index + 1
            full_path = out_dir / f"{number:03d}.png"
            thumb_path = out_dir / f"{number:03d}-thumb.png"
            try:
                page = document[index]
                try:
                    width, height = page.get_size()
                    image = page.render(scale=FULL_EDGE / max(width, height)).to_pil()
                finally:
                    page.close()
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
        document.close()
