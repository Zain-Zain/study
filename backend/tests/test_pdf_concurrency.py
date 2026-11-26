import threading
from pathlib import Path

import pytest

from app.pdf.render import render_pages
from app.pdf.validate import inspect_pdf
from tests.pdf_factory import make_pdf, text_page

PRIVATE = Path(__file__).parent / "fixtures" / "private"
REAL = [PRIVATE / "LinearRegression_NQ2k25.pdf", PRIVATE / "ClassificationLR.pdf"]


def _hammer(pdfs: list[Path], out_root: Path, expected_pages: list[int], renders: int):
    """One thread renders in a loop while another inspects continuously."""
    errors: list[str] = []
    stop = threading.Event()

    def render_loop() -> None:
        try:
            for i in range(renders):
                out = out_root / f"r{i}"
                out.mkdir()
                results = list(render_pages(pdfs[i % len(pdfs)], out))
                bad = [r for r in results if not r.ok]
                if bad:
                    errors.append(f"render failed: {bad[0]}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"render raised: {exc!r}")
        finally:
            stop.set()

    def inspect_loop() -> None:
        i = 0
        try:
            while not stop.is_set():
                k = i % len(pdfs)
                got = inspect_pdf(pdfs[k], 150)
                if got != expected_pages[k]:
                    errors.append(f"inspect gave {got}, wanted {expected_pages[k]}")
                i += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(f"inspect raised: {exc!r}")

    threads = [threading.Thread(target=render_loop), threading.Thread(target=inspect_loop)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return errors


def test_render_and_inspect_concurrently(tmp_path: Path):
    pdf = make_pdf(tmp_path / "a.pdf", [text_page(f"P{i}", ["a", "b"]) for i in range(3)])
    assert _hammer([pdf], tmp_path, [3], renders=30) == []


@pytest.mark.real_pdf
def test_render_and_inspect_concurrently_real(tmp_path: Path):
    if not all(p.exists() for p in REAL):
        pytest.skip("private lecture PDFs not present")
    assert _hammer(REAL, tmp_path, [35, 60], renders=2) == []
