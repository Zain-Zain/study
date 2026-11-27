import logging
import re
import statistics
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

# pdfminer logs routine font/colour-space notices at WARNING for real-world PDFs.
logging.getLogger("pdfminer").setLevel(logging.ERROR)

MIN_CHARS = 60
MAX_IMAGE_COVERAGE = 0.40
BULLET_GLYPHS = "•◦▪▫‣⁃●○■□–➢➤✓✔-"
BULLET_RE = re.compile(rf"^[{re.escape(BULLET_GLYPHS)}]\s+")
NUMBER_RE = re.compile(r"^\s*\d{1,2}[.)]\s+\S")
MONO_MARKERS = ("mono", "courier", "consolas", "menlo", "code", "inconsolata")
BULLET_CLUSTER_PT = 6
HEADING_ZONE = 0.25
HEADING_RATIO = 1.15
MONO_SHARE = 0.6
BOX_JOIN_GAP_PT = 6
CONTINUATION_MAX_INDENT_PT = 80
MIN_TABLE_ROWS = 2
MIN_TABLE_COLS = 2
MIN_TABLE_FILL = 0.5
TABLE_TEXT_SHARE = 0.8
HEADING_LINE_RATIO = 0.9
FOOTER_ZONE = 0.10


@dataclass(frozen=True)
class PageExtract:
    text: str
    blocks: list[dict]
    char_count: int
    image_coverage: float
    needs_vision: bool
    error: str | None = None


def _item_text(text: str) -> str | None:
    """The bullet text if this line starts a list item (glyph or number), else None.

    A glyph is dropped; a number stays, so "1. Load the data" keeps its order."""
    text = text.strip()
    glyph = BULLET_RE.match(text + " ")
    if glyph:
        return text[glyph.end() :].strip() if glyph.end() <= len(text) else ""
    if NUMBER_RE.match(text):
        return text
    return None


def needs_vision(char_count: int, image_coverage: float) -> bool:
    return char_count < MIN_CHARS or image_coverage >= MAX_IMAGE_COVERAGE


def extract_pages(path: Path) -> Iterator[PageExtract]:
    with pdfplumber.open(path, laparams={}) as pdf:
        for page in pdf.pages:
            try:
                yield _extract_page(page)
            except Exception as exc:  # noqa: BLE001 - report the failure, keep going
                yield PageExtract("", [], 0, 0.0, True, error=str(exc))
            finally:
                page.close()


def _centre_in(obj: dict, bbox: tuple[float, float, float, float]) -> bool:
    cx, cy = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
    return bbox[0] <= cx <= bbox[2] and bbox[1] <= cy <= bbox[3]


def _box_bbox(box: dict) -> tuple[float, float, float, float]:
    return (box["x0"], box["top"], box["x1"], box["bottom"])


def _image_coverage(page) -> float:
    x0, top, x1, bottom = page.bbox
    page_area = (x1 - x0) * (bottom - top)
    if page_area <= 0:
        return 0.0
    covered = 0.0
    for image in page.images:
        w = min(image["x1"], x1) - max(image["x0"], x0)
        h = min(image["bottom"], bottom) - max(image["top"], top)
        if w > 0 and h > 0:
            covered += w * h
    return min(1.0, covered / page_area)


def _is_mono(chars: list[dict]) -> bool:
    visible = [c for c in chars if c["text"].strip()]
    if not visible:
        return False
    mono = sum(1 for c in visible if any(m in c["fontname"].lower() for m in MONO_MARKERS))
    return mono / len(visible) >= MONO_SHARE


def _cluster_levels(x0s: list[float]) -> dict[float, int]:
    """Rank bullet x0 values, merging those within BULLET_CLUSTER_PT of the previous one."""
    levels: dict[float, int] = {}
    level, previous = -1, None
    for x in sorted(set(x0s)):
        if previous is None or x - previous > BULLET_CLUSTER_PT:
            level += 1
        levels[x] = level
        previous = x
    return levels


def _extract_page(page) -> PageExtract:
    boxes = page.objects.get("textboxhorizontal", [])
    footers = [b for b in boxes if _is_slide_number(page, b)]
    boxes = [b for b in boxes if b not in footers]
    chars = [c for c in page.chars if not any(_centre_in(c, _box_bbox(f)) for f in footers)]
    all_lines = page.objects.get("textlinehorizontal", [])

    tables = _real_tables(page)
    kept = [b for b in boxes if not any(_covered_by_table(b, t) for t in tables)]

    box_chars = {id(b): [c for c in chars if _centre_in(c, _box_bbox(b))] for b in kept}
    box_lines: dict[int, list[dict]] = {id(b): [] for b in kept}
    for line in all_lines:
        for b in kept:
            if _centre_in(line, _box_bbox(b)):
                box_lines[id(b)].append(line)
                break

    heading_box = _find_heading(page, kept, box_chars, chars)
    heading_lines: list[dict] = []
    if heading_box is not None:
        heading_lines, box_lines[id(heading_box)] = _split_heading(
            box_lines[id(heading_box)], box_chars[id(heading_box)]
        )

    bullet_x0s = [
        ln["x0"]
        for b in kept
        if not _is_mono(box_chars[id(b)])
        for ln in box_lines[id(b)]
        if _item_text(ln["text"]) is not None
    ]
    levels = _cluster_levels(bullet_x0s)

    blocks: list[dict] = []
    open_bullet: _OpenBullet | None = None
    table_blocks = sorted(
        ((bbox[1], {"type": "table", "text": "", "rows": rows}) for bbox, rows in tables),
        key=lambda item: item[0],
    )
    for box in kept:
        while table_blocks and table_blocks[0][0] <= box["top"]:
            blocks.append(table_blocks.pop(0)[1])
        lines = [ln["text"].strip() for ln in box_lines[id(box)] if ln["text"].strip()]
        if box is heading_box:
            blocks.append({"type": "heading", "text": " ".join(heading_lines)})
            open_bullet = None
        if not lines:
            continue
        if box is heading_box:
            new_blocks, open_bullet = _text_blocks(box_lines[id(box)], levels, None)
            blocks.extend(new_blocks)
        elif _is_mono(box_chars[id(box)]):
            blocks.append({"type": "code", "text": "\n".join(lines)})
            open_bullet = None
        else:
            new_blocks, open_bullet = _text_blocks(box_lines[id(box)], levels, open_bullet)
            blocks.extend(new_blocks)
    blocks.extend(block for _, block in table_blocks)

    words = [
        w
        for w in page.extract_words()
        if not any(_centre_in(w, _box_bbox(f)) for f in footers)
    ]
    char_count = sum(len("".join(w["text"].split())) for w in words)
    coverage = _image_coverage(page)
    return PageExtract(
        text="\n".join(_block_text(b) for b in blocks),
        blocks=blocks,
        char_count=char_count,
        image_coverage=coverage,
        needs_vision=needs_vision(char_count, coverage),
    )


def _is_slide_number(page, box: dict) -> bool:
    """A box of only digits in the bottom FOOTER_ZONE of the page is a slide number."""
    text = box["text"].strip()
    footer_top = page.bbox[3] - (page.bbox[3] - page.bbox[1]) * FOOTER_ZONE
    return text.isdigit() and box["top"] >= footer_top


def _split_heading(lines: list[dict], chars: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split the heading box into its title lines and the rest.

    The title is the leading lines at (about) the box's largest char size, up to the first bullet.
    pdfminer sometimes puts the title and its bullets in one box."""

    def line_size(line: dict) -> float:
        sized = [c["size"] for c in chars if c["text"].strip() and _centre_in(c, _box_bbox(line))]
        return max(sized) if sized else 0

    ordered = [ln for ln in lines if ln["text"].strip()]
    biggest = max((line_size(ln) for ln in ordered), default=0)
    split = 0
    for ln in ordered:
        if _item_text(ln["text"]) is not None or line_size(ln) < HEADING_LINE_RATIO * biggest:
            break
        split += 1
    if split == 0:  # never leave the heading empty
        split = 1
    return [ln["text"].strip() for ln in ordered[:split]], ordered[split:]


def _find_heading(page, kept: list[dict], box_chars: dict, chars: list[dict]) -> dict | None:
    if not kept:
        return None
    sizes = [c["size"] for c in chars if c["text"].strip()]
    median = statistics.median(sizes) if sizes else 0

    def box_size(b: dict) -> float:
        sized = [c["size"] for c in box_chars[id(b)] if c["text"].strip()]
        return max(sized) if sized else 0

    def eligible(b: dict) -> bool:
        return not _is_mono(box_chars[id(b)]) and _item_text(b["text"]) is None

    if len(kept) == 1:
        only = kept[0]
        return only if box_size(only) > 0 and eligible(only) else None
    zone = page.bbox[1] + (page.bbox[3] - page.bbox[1]) * HEADING_ZONE
    candidates = [b for b in kept if b["top"] <= zone and eligible(b)]
    if not candidates:
        return None
    best = max(candidates, key=box_size)
    return best if box_size(best) >= HEADING_RATIO * median else None


def _continues(line: dict, bullet_x0: float, bullet_bottom: float) -> bool:
    """Is this line (first of a new box) the wrapped tail of the bullet above it?"""
    return (
        0 < line["x0"] - bullet_x0 <= CONTINUATION_MAX_INDENT_PT
        and abs(line["top"] - bullet_bottom) <= BOX_JOIN_GAP_PT
    )


@dataclass
class _OpenBullet:
    """A bullet that later lines may still continue (pdfminer sometimes splits a wrapped
    bullet into two overlapping text boxes, so this carries across boxes)."""

    block: dict
    x0: float
    bottom: float


def _text_blocks(
    lines: list[dict], levels: dict[float, int], carried: _OpenBullet | None = None
) -> tuple[list[dict], _OpenBullet | None]:
    blocks: list[dict] = []
    paragraph: list[str] = []
    bullet = carried.block if carried else None
    bullet_x0 = carried.x0 if carried else 0.0
    bottom = carried.bottom if carried else 0.0
    first = True

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append({"type": "paragraph", "text": " ".join(paragraph)})
            paragraph.clear()

    for ln in lines:
        text = ln["text"].strip()
        if not text:
            continue
        item = _item_text(text)
        if first and bullet is not None and (item is not None or not _continues(ln, bullet_x0, bottom)):
            bullet = None  # a carried bullet only continues into an adjacent, glyph-less line
        first = False
        if item is not None:
            flush_paragraph()
            bullet_x0 = ln["x0"]
            bullet = {
                "type": "bullet",
                "text": item,
                "level": levels.get(bullet_x0, 0),
            }
            blocks.append(bullet)
        elif bullet is not None and ln["x0"] > bullet_x0:
            bullet["text"] = f"{bullet['text']} {text}".strip()
        else:
            bullet = None
            paragraph.append(text)
        bottom = ln["bottom"]
    flush_paragraph()
    return blocks, (_OpenBullet(bullet, bullet_x0, bottom) if bullet is not None else None)


def _clean_rows(rows: list[list[str | None]]) -> list[list[str]]:
    return [[(cell or "").strip() for cell in row] for row in rows]


def _real_tables(page) -> list[tuple[tuple[float, float, float, float], list[list[str]]]]:
    """Tables worth keeping: all-empty rows removed, then at least 2 rows, 2 columns and
    half the cells filled. Sparse or false grids are discarded so their text stays as text."""
    found = []
    for table in page.find_tables():
        rows = [r for r in _clean_rows(table.extract()) if any(r)]
        cells = [c for r in rows for c in r]
        if len(rows) < MIN_TABLE_ROWS or max((len(r) for r in rows), default=0) < MIN_TABLE_COLS:
            continue
        if sum(1 for c in cells if c) / len(cells) < MIN_TABLE_FILL:
            continue
        found.append((table.bbox, rows))
    return found


def _covered_by_table(box: dict, table) -> bool:
    """A box is table text only if it sits in the table and its words are in the cells."""
    bbox, rows = table
    if not _centre_in(box, bbox):
        return False
    box_words = box["text"].split()
    if not box_words:
        return True
    cell_words = {w for row in rows for cell in row for w in cell.split()}
    return sum(1 for w in box_words if w in cell_words) / len(box_words) >= TABLE_TEXT_SHARE


def _block_text(block: dict) -> str:
    kind = block["type"]
    if kind == "bullet":
        return "  " * block["level"] + "- " + block["text"]
    if kind == "table":
        return "\n".join(" | ".join(row) for row in block["rows"])
    return block["text"]
