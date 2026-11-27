from pathlib import Path

import pytest

from app.pdf import extract as extract_module
from app.pdf.extract import PageExtract, extract_pages, needs_vision
from tests.pdf_factory import (
    blank_page,
    bullet_above_title_page,
    code_page,
    flat_text_page,
    image_only_page,
    make_pdf,
    numbered_page,
    slide_number_page,
    sparse_grid_page,
    table_page,
    text_page,
    title_with_bullets_page,
    two_column_page,
    wrapped_bullet_page,
)


def _page(tmp_path: Path, builder):
    return next(extract_pages(make_pdf(tmp_path / "a.pdf", [builder])))


def _bullets(page):
    return [b for b in page.blocks if b["type"] == "bullet"]


def test_heading_and_bullet_levels(tmp_path: Path):
    page = _page(
        tmp_path,
        text_page(
            "Gradient Descent",
            [("Learning rate controls step size", 0), ("Too large diverges", 1)],
        ),
    )
    assert page.blocks[0] == {"type": "heading", "text": "Gradient Descent"}
    bullets = _bullets(page)
    assert [(b["text"], b["level"]) for b in bullets] == [
        ("Learning rate controls step size", 0),
        ("Too large diverges", 1),
    ]


def test_wrapped_bullet_is_one_block(tmp_path: Path):
    page = _page(
        tmp_path, wrapped_bullet_page("Title", "The first half of it", "and the second half")
    )
    bullets = _bullets(page)
    assert len(bullets) == 1
    assert bullets[0]["text"] == "The first half of it and the second half"


def test_numbered_items_split(tmp_path: Path):
    page = _page(
        tmp_path,
        numbered_page(
            "Workflow", [("Load the data", "from the csv file"), ("Fit the model", None)]
        ),
    )
    bullets = _bullets(page)
    assert [b["text"] for b in bullets] == [
        "1. Load the data from the csv file",
        "2. Fit the model",
    ]
    assert page.blocks[0] == {"type": "heading", "text": "Workflow"}


def test_monospace_lines_become_code(tmp_path: Path):
    page = _page(tmp_path, code_page(["import numpy as np", "x = np.zeros(3)"]))
    code = [b for b in page.blocks if b["type"] == "code"]
    assert len(code) == 1
    assert code[0]["text"] == "import numpy as np\nx = np.zeros(3)"


def test_table_block_and_no_duplicate_text(tmp_path: Path):
    rows = [["Technique", "Purpose"], ["Scaling", "Make features comparable"]]
    page = _page(tmp_path, table_page(rows))
    tables = [b for b in page.blocks if b["type"] == "table"]
    assert len(tables) == 1
    assert tables[0]["rows"] == rows
    others = [b for b in page.blocks if b["type"] != "table"]
    assert not any("Scaling" in b["text"] for b in others)
    assert "Scaling | Make features comparable" in page.text


def test_two_columns_not_interleaved(tmp_path: Path):
    page = _page(
        tmp_path,
        two_column_page(["Alpha one", "Alpha two"], ["Beta one", "Beta two"]),
    )
    text = page.text
    assert max(text.index("Alpha one"), text.index("Alpha two")) < min(
        text.index("Beta one"), text.index("Beta two")
    )


def test_image_only_page_flagged(tmp_path: Path):
    page = _page(tmp_path, image_only_page())
    assert page.char_count == 0
    assert page.image_coverage >= 0.4
    assert page.needs_vision


def test_blank_page_flagged(tmp_path: Path):
    page = _page(tmp_path, blank_page())
    assert page.char_count == 0
    assert page.image_coverage == 0.0
    assert page.needs_vision
    assert page.error is None


@pytest.mark.parametrize(
    ("char_count", "coverage", "expected"),
    [(59, 0.0, True), (60, 0.0, False), (500, 0.39, False), (500, 0.40, True)],
)
def test_needs_vision_thresholds(char_count: int, coverage: float, expected: bool):
    assert needs_vision(char_count, coverage) is expected


def test_slide_text_format(tmp_path: Path):
    page = _page(
        tmp_path,
        text_page(
            "Gradient Descent",
            [("Learning rate controls step size", 0), ("Too large diverges", 1)],
        ),
    )
    assert page.text == (
        "Gradient Descent\n- Learning rate controls step size\n  - Too large diverges"
    )


def test_bullet_box_is_never_the_heading(tmp_path: Path):
    page = _page(tmp_path, bullet_above_title_page("Real Title", "Big bullet"))
    headings = [b for b in page.blocks if b["type"] == "heading"]
    assert [h["text"] for h in headings] == ["Real Title"]
    assert "Big bullet" in [b["text"] for b in _bullets(page)]


def test_text_over_sparse_grid_is_kept(tmp_path: Path):
    lines = ["Gradient descent updates every weight", "using the slope of the loss surface"]
    page = _page(tmp_path, sparse_grid_page(lines))
    assert "Gradient descent updates every weight" in page.text
    assert "using the slope of the loss surface" in page.text


def test_failing_page_is_reported_and_iteration_continues(tmp_path: Path, monkeypatch):
    path = make_pdf(
        tmp_path / "a.pdf",
        [text_page(t, ["Some body text for the slide"]) for t in ("Slide One", "Slide Two", "Slide Three")],
    )
    real = extract_module._extract_page
    calls = []

    def flaky(page):
        calls.append(page.page_number)
        if page.page_number == 2:
            raise RuntimeError("boom")
        return real(page)

    monkeypatch.setattr(extract_module, "_extract_page", flaky)
    pages = list(extract_pages(path))
    assert pages[1] == PageExtract("", [], 0, 0.0, True, error="boom")
    assert pages[0].blocks[0] == {"type": "heading", "text": "Slide One"} and pages[0].error is None
    assert pages[2].blocks[0] == {"type": "heading", "text": "Slide Three"} and pages[2].error is None
    assert calls == [1, 2, 3]


def test_title_sharing_a_box_with_its_bullets(tmp_path: Path):
    page = _page(
        tmp_path,
        title_with_bullets_page("Week2: Supervised Learning", ["First bullet", "Second bullet"]),
    )
    assert page.blocks[0] == {"type": "heading", "text": "Week2: Supervised Learning"}
    assert [(b["type"], b["text"]) for b in page.blocks[1:]] == [
        ("bullet", "First bullet"),
        ("bullet", "Second bullet"),
    ]


def test_title_box_really_is_shared(tmp_path: Path):
    import pdfplumber

    pdf = make_pdf(
        tmp_path / "a.pdf", [title_with_bullets_page("Title", ["First bullet", "Second bullet"])]
    )
    with pdfplumber.open(pdf, laparams={}) as doc:
        boxes = doc.pages[0].objects["textboxhorizontal"]
    assert len(boxes) == 1 and "•" in boxes[0]["text"] and "Title" in boxes[0]["text"]


def test_no_heading_when_top_text_is_not_larger(tmp_path: Path):
    page = _page(tmp_path, flat_text_page(["Intro line", "Another line"]))
    assert [b["type"] for b in page.blocks] == ["paragraph", "paragraph"]


def test_slide_number_in_footer_is_dropped(tmp_path: Path):
    with_number = _page(tmp_path, slide_number_page("Title", ["alpha beta"], "7"))
    without = _page(tmp_path, text_page("Title", ["alpha beta"]))
    assert all(b["text"] != "7" for b in with_number.blocks)
    assert with_number.blocks == without.blocks
    assert with_number.char_count == without.char_count
