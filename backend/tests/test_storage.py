from pathlib import Path

import pytest

from app.services import storage


def test_paths_layout(tmp_path):
    key = storage.new_storage_key()
    d = storage.lecture_dir(tmp_path, 3, key)
    assert d == tmp_path / "3" / key
    assert storage.source_path(d) == d / "source.pdf"
    assert storage.slides_dir(d) == d / "slides"
    assert storage.slide_image_path(d, 7, "thumb").name == "007-thumb.png"
    assert storage.slide_image_path(d, 7, "full").name == "007.png"


@pytest.mark.parametrize("key", ["../x", "ABC", "", "a" * 33])
def test_rejects_bad_storage_key(tmp_path, key):
    with pytest.raises(ValueError):
        storage.lecture_dir(tmp_path, 1, key)


def test_remove_lecture_dir(tmp_path):
    d = storage.lecture_dir(tmp_path, 1, storage.new_storage_key())
    storage.slides_dir(d).mkdir(parents=True)
    storage.source_path(d).write_bytes(b"x")
    storage.remove_lecture_dir(d)
    assert not d.exists()
    storage.remove_lecture_dir(Path(d))  # missing dir is fine
