from pathlib import Path

import pytest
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


@pytest.mark.parametrize("failing", ["002.png", "002-thumb.png"])
def test_failed_page_leaves_no_files_and_others_render(tmp_path: Path, monkeypatch, failing: str):
    out = tmp_path / "slides"
    out.mkdir()
    original_save = Image.Image.save

    def flaky_save(self, fp, *args, **kwargs):
        if Path(fp).name == failing:
            raise OSError("disk full")
        return original_save(self, fp, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "save", flaky_save)
    results = list(render_pages(_make(tmp_path), out))
    assert [r.ok for r in results] == [True, False, True]
    assert results[1].error == "disk full"
    assert results[0].error is None and results[2].error is None
    assert sorted(p.name for p in out.iterdir()) == [
        "001-thumb.png",
        "001.png",
        "003-thumb.png",
        "003.png",
    ]
