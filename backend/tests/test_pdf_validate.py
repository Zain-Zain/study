import os
from pathlib import Path

import pytest

from app.core.errors import AppError
from app.pdf.validate import inspect_pdf
from tests.pdf_factory import blank_page, make_encrypted_pdf, make_pdf, text_page

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_valid_pdf_returns_page_count(tmp_path: Path):
    path = make_pdf(tmp_path / "a.pdf", [text_page("A", ["x"]), blank_page(), blank_page()])
    assert inspect_pdf(path, max_pages=150) == 3


@pytest.mark.parametrize("content", [PNG_BYTES, b"just some plain text", b""])
def test_rejects_non_pdf(tmp_path: Path, content: bytes):
    path = tmp_path / "a.pdf"
    path.write_bytes(content)
    with pytest.raises(AppError) as exc:
        inspect_pdf(path, max_pages=150)
    assert exc.value.status_code == 415
    assert exc.value.code == "not_a_pdf"


def test_rejects_garbage_after_header(tmp_path: Path):
    path = tmp_path / "a.pdf"
    path.write_bytes(b"%PDF-1.7\n" + os.urandom(4096))
    with pytest.raises(AppError) as exc:
        inspect_pdf(path, max_pages=150)
    assert exc.value.status_code == 422
    assert exc.value.code == "unreadable_pdf"


def test_rejects_encrypted(tmp_path: Path):
    path = make_encrypted_pdf(tmp_path / "a.pdf")
    with pytest.raises(AppError) as exc:
        inspect_pdf(path, max_pages=150)
    assert exc.value.status_code == 422
    assert exc.value.code == "encrypted_pdf"


def test_rejects_too_many_pages(tmp_path: Path):
    path = make_pdf(tmp_path / "a.pdf", [blank_page(), blank_page(), blank_page()])
    with pytest.raises(AppError) as exc:
        inspect_pdf(path, max_pages=2)
    assert exc.value.status_code == 422
    assert exc.value.code == "too_many_pages"
    assert "3" in exc.value.message
