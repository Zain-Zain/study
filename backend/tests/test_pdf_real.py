from pathlib import Path

import pytest

from app.pdf.extract import PageExtract, extract_pages

pytestmark = pytest.mark.real_pdf

PRIVATE = Path(__file__).parent / "fixtures" / "private"
LINEAR = PRIVATE / "LinearRegression_NQ2k25.pdf"
CLASSIFICATION = PRIVATE / "ClassificationLR.pdf"

if not (LINEAR.exists() and CLASSIFICATION.exists()):
    pytest.skip("private lecture PDFs not present", allow_module_level=True)


@pytest.fixture(scope="module")
def linear() -> list[PageExtract]:
    return list(extract_pages(LINEAR))


@pytest.fixture(scope="module")
def classification() -> list[PageExtract]:
    return list(extract_pages(CLASSIFICATION))


def _flags(pages: list[PageExtract], numbers: set[int]) -> dict[int, bool]:
    return {n: pages[n - 1].needs_vision for n in numbers}


def test_linear_regression_structure(linear):
    assert len(linear) == 35
    slide = linear[4]
    assert slide.blocks[0]["type"] == "heading"
    assert slide.blocks[0]["text"] == "Linear Regression Scenario"
    bullets = [b for b in slide.blocks if b["type"] == "bullet"]
    assert len(bullets) >= 5
    assert bullets[0]["text"] == "Context:"
    assert any(
        b["text"].startswith("Imagine you work") and "particular neighborhood" in b["text"]
        for b in bullets
    )


def test_linear_regression_needs_vision(linear):
    vision = {3, 7, 9, 11, 12, 13, 15, 16, 17, 18, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 34}
    assert all(_flags(linear, vision).values())
    assert not any(_flags(linear, {5, 14, 31, 32}).values())


def test_classification_structure(classification):
    assert len(classification) == 60
    blocks = classification[34].blocks
    assert any(b["type"] == "table" for b in blocks)
    explanation = [
        b
        for b in blocks
        if b["text"].startswith("For this dataset, the logistic regression has three coefficients")
    ]
    assert explanation
    assert all("X1" not in b["text"] and "2.7810836" not in b["text"] for b in explanation)


def test_classification_needs_vision(classification):
    assert all(_flags(classification, {11, 12, 13, 14, 15}).values())
    assert not any(_flags(classification, {8, 17, 48, 50}).values())


def test_classification_slide_35_keeps_text_and_real_tables(classification):
    blocks = classification[34].blocks
    assert blocks[0] == {
        "type": "heading",
        "text": "Example: Logistic Regression by Stochastic Gradient Descent",
    }
    assert any(b["type"] != "table" and "We first determine" in b["text"] for b in blocks)
    for table in (b for b in blocks if b["type"] == "table"):
        assert all(any(cell for cell in row) for row in table["rows"])


@pytest.mark.parametrize(
    ("deck", "number"), [("linear", 1), ("linear", 4), ("classification", 18)]
)
def test_title_and_bullets_in_one_box_are_split(request, deck, number):
    blocks = request.getfixturevalue(deck)[number - 1].blocks
    assert blocks[0]["type"] == "heading"
    assert "•" not in blocks[0]["text"]
    assert any(b["type"] == "bullet" for b in blocks)


def test_linear_regression_first_slide_heading(linear):
    assert linear[0].blocks[0]["text"] == "Week2: Supervised Learning"


def test_no_heading_contains_a_bullet_glyph(linear, classification):
    for pages in (linear, classification):
        for page in pages:
            assert all("•" not in b["text"] for b in page.blocks if b["type"] == "heading")
