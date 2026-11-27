"""reportlab builders for small lecture-style PDFs used in tests."""

from collections.abc import Callable, Sequence
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

LANDSCAPE = (960, 540)
PORTRAIT = (540, 960)

# The standard Helvetica font can't round-trip the bullet glyph; Vera (bundled with reportlab) can.
pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))

PageBuilder = Callable[[Canvas], None]
Bullet = str | tuple[str, int]


def make_pdf(path: Path, pages: Sequence[PageBuilder], *, encrypt: str | None = None) -> Path:
    canvas = Canvas(str(path), pagesize=LANDSCAPE, encrypt=encrypt)
    for build in pages:
        canvas.setPageSize(LANDSCAPE)
        build(canvas)
        canvas.showPage()
    canvas.save()
    return path


def make_encrypted_pdf(path: Path) -> Path:
    return make_pdf(path, [blank_page()], encrypt="secret")


def _title(c: Canvas, title: str) -> None:
    c.setFont("Helvetica-Bold", 40)
    c.drawString(50, LANDSCAPE[1] - 80, title)


def text_page(title: str, bullets: Sequence[Bullet]) -> PageBuilder:
    def build(c: Canvas) -> None:
        _title(c, title)
        c.setFont("Vera", 24)
        y = LANDSCAPE[1] - 160
        for bullet in bullets:
            text, level = (bullet, 0) if isinstance(bullet, str) else bullet
            c.drawString(60 + 40 * level, y, f"• {text}")
            y -= 50

    return build


def wrapped_bullet_page(title: str, first: str, second: str) -> PageBuilder:
    """One bullet whose text wraps onto a second line indented under the text."""

    def build(c: Canvas) -> None:
        _title(c, title)
        c.setFont("Vera", 24)
        y = LANDSCAPE[1] - 160
        c.drawString(60, y, f"• {first}")
        c.drawString(60 + 17, y - 28, second)

    return build


def numbered_page(title: str, items: Sequence[tuple[str, str | None]]) -> PageBuilder:
    """Numbered steps; an item's second element is a wrapped line indented under its text."""

    def build(c: Canvas) -> None:
        _title(c, title)
        c.setFont("Vera", 24)
        y = LANDSCAPE[1] - 160
        for n, (text, tail) in enumerate(items, 1):
            c.drawString(60, y, f"{n}. {text}")
            if tail:
                y -= 28
                c.drawString(60 + 30, y, tail)
            y -= 50

    return build


def two_column_page(left: Sequence[str], right: Sequence[str]) -> PageBuilder:
    def build(c: Canvas) -> None:
        c.setFont("Helvetica", 24)
        for x, lines in ((50, left), (560, right)):
            y = LANDSCAPE[1] - 120
            for line in lines:
                c.drawString(x, y, line)
                y -= 30

    return build


def code_page(lines: Sequence[str]) -> PageBuilder:
    def build(c: Canvas) -> None:
        c.setFont("Courier", 20)
        y = LANDSCAPE[1] - 150
        for line in lines:
            c.drawString(60, y, line)
            y -= 26

    return build


def table_page(rows: Sequence[Sequence[str]]) -> PageBuilder:
    def build(c: Canvas) -> None:
        c.setFont("Helvetica", 20)
        col_w, row_h = 300, 40
        x0, top = 80, LANDSCAPE[1] - 120
        for r, row in enumerate(rows):
            for k, cell in enumerate(row):
                x, y = x0 + k * col_w, top - r * row_h
                c.rect(x, y - row_h, col_w, row_h)
                c.drawString(x + 10, y - row_h + 13, cell)

    return build


def image_only_page() -> PageBuilder:
    def build(c: Canvas) -> None:
        image = Image.new("RGB", (400, 225))
        image.putdata([(x % 256, y % 256, (x + y) % 256) for y in range(225) for x in range(400)])
        c.drawImage(ImageReader(image), 40, 40, width=880, height=460)

    return build


def blank_page() -> PageBuilder:
    return lambda c: None


def portrait_page() -> PageBuilder:
    def build(c: Canvas) -> None:
        c.setPageSize(PORTRAIT)
        c.setFont("Helvetica", 24)
        c.drawString(50, PORTRAIT[1] - 80, "Portrait page")

    return build


def bullet_above_title_page(title: str, bullet: str) -> PageBuilder:
    """A bullet at the top of the page set larger than the title below it."""

    def build(c: Canvas) -> None:
        c.setFont("Vera", 44)
        c.drawString(50, LANDSCAPE[1] - 50, f"\u2022 {bullet}")
        c.setFont("Helvetica-Bold", 30)
        c.drawString(50, LANDSCAPE[1] - 125, title)
        c.setFont("Vera", 20)
        for i, text in enumerate(["Something else entirely", "More body text here", "Even more text"]):
            c.drawString(60, LANDSCAPE[1] - 220 - 40 * i, f"\u2022 {text}")

    return build


def sparse_grid_page(paragraph: Sequence[str]) -> PageBuilder:
    """A drawn 2x2 grid with one filled cell, over which a paragraph is written."""

    def build(c: Canvas) -> None:
        c.setFont("Helvetica", 20)
        x0, top, col_w, row_h = 80, LANDSCAPE[1] - 120, 400, 150
        for r in range(2):
            for k in range(2):
                c.rect(x0 + k * col_w, top - (r + 1) * row_h, col_w, row_h)
        c.drawString(x0 + 10, top - 30, "Key")
        y = top - 70
        for line in paragraph:
            c.drawString(x0 + 10, y, line)
            y -= 26

    return build


def title_with_bullets_page(title: str, bullets: Sequence[str]) -> PageBuilder:
    """A title and its bullets set tightly enough that pdfminer groups them into one text box."""

    def build(c: Canvas) -> None:
        c.setFont("Helvetica-Bold", 40)
        y = LANDSCAPE[1] - 80
        c.drawString(50, y, title)
        c.setFont("Vera", 24)
        y -= 44
        for text in bullets:
            c.drawString(50, y, f"• {text}")
            y -= 30

    return build


def slide_number_page(title: str, bullets: Sequence[str], number: str) -> PageBuilder:
    """A normal slide with a bare slide number in the bottom-right corner."""

    def build(c: Canvas) -> None:
        text_page(title, bullets)(c)
        c.setFont("Helvetica", 14)
        c.drawString(LANDSCAPE[0] - 60, 20, number)

    return build


def flat_text_page(lines: Sequence[str]) -> PageBuilder:
    """Same-size text only, with the first line slightly larger than the rest (under the 1.15x ratio)."""

    def build(c: Canvas) -> None:
        y = LANDSCAPE[1] - 80
        for i, line in enumerate(lines):
            c.setFont("Helvetica", 24 if i == 0 else 22)
            c.drawString(50, y, line)
            y -= 80

    return build
