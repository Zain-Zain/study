from pathlib import Path

from PIL import Image

from app.pdf.render import render_pages
from tests.pdf_factory import blank_page, make_pdf, portrait_page, text_page


def _make(tmp_path: Path) -> Path:
    return make_pdf(
        tmp_path / "a.pdf", [text_page("One", ["a"]), blank_page(), portrait_page()]
    )


def test_renders_full_and_thumb(tmp_path: Path):
    out = tmp_path / "slides"
    out.mkdir()
    list(render_pages(_make(tmp_path), out))
    assert len(list(out.iterdir())) == 6
    for n in (1, 2):
        with Image.open(out / f"{n:03d}.png") as full, Image.open(out / f"{n:03d}-thumb.png") as t:
            assert max(full.size) == 1280
            assert max(t.size) == 320
    with Image.open(out / "003.png") as full, Image.open(out / "003-thumb.png") as t:
        assert full.size[1] == 1280
        assert t.size[1] == 320


def test_render_reports_each_page(tmp_path: Path):
    out = tmp_path / "slides"
    out.mkdir()
    results = list(render_pages(_make(tmp_path), out))
    assert [r.number for r in results] == [1, 2, 3]
    assert all(r.ok and r.error is None for r in results)
