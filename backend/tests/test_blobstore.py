import io
import shutil

import pytest
from pydantic import SecretStr

from app.jobs.queue import run_pending_jobs
from app.services import blobstore
from tests.lecture_seed import four_page_pdf


class FakeS3:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def upload_file(self, filename, bucket, key):
        assert bucket == "bkt"
        with open(filename, "rb") as f:
            self.objects[key] = f.read()

    def download_file(self, bucket, key, filename):
        assert bucket == "bkt"
        with open(filename, "wb") as f:
            f.write(self.objects[key])

    def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):
        keys = sorted(k for k in self.objects if k.startswith(Prefix))
        start = int(ContinuationToken or 0)
        page = keys[start : start + 2]  # tiny pages so pagination is exercised
        out = {"Contents": [{"Key": k} for k in page]}
        if start + 2 < len(keys):
            out["NextContinuationToken"] = str(start + 2)
        return out

    def delete_objects(self, Bucket, Delete):
        for o in Delete["Objects"]:
            del self.objects[o["Key"]]


@pytest.fixture
def s3():
    fake = FakeS3()
    blobstore.set_client(fake)
    yield fake
    blobstore.set_client(None)


@pytest.fixture
def r2(settings, s3):
    return settings.model_copy(update={"r2_bucket": "bkt"}), s3


def test_noop_without_bucket(settings, tmp_path):
    blobstore.set_client(object())  # any call on it would blow up
    try:
        d = settings.uploads_dir / "1" / "a"
        blobstore.push_dir(settings, d)
        blobstore.pull_dir(settings, d)
        blobstore.delete_dir(settings, d)
    finally:
        blobstore.set_client(None)


def test_push_pull_delete_roundtrip(r2):
    settings, s3 = r2
    d = settings.uploads_dir / "1" / "abc"
    (d / "slides").mkdir(parents=True)
    (d / "source.pdf").write_bytes(b"pdf")
    for n in "123":
        (d / "slides" / f"{n}.png").write_bytes(n.encode())
    blobstore.push_dir(settings, d)
    assert sorted(s3.objects) == [
        "1/abc/slides/1.png", "1/abc/slides/2.png", "1/abc/slides/3.png", "1/abc/source.pdf",
    ]
    (d / "slides" / "1.png").write_bytes(b"local")
    blobstore.pull_dir(settings, d)  # local dir has files: untouched
    assert (d / "slides" / "1.png").read_bytes() == b"local"
    shutil.rmtree(d)
    blobstore.pull_dir(settings, d)  # missing: restored, across pages
    assert (d / "slides" / "3.png").read_bytes() == b"3" and (d / "source.pdf").read_bytes() == b"pdf"
    d.joinpath("source.pdf").unlink()
    shutil.rmtree(d / "slides")
    blobstore.pull_dir(settings, d)  # empty dir counts as missing
    assert (d / "source.pdf").exists()
    s3.objects["1/abd/source.pdf"] = b"x"
    blobstore.delete_dir(settings, d)
    assert list(s3.objects) == ["1/abd/source.pdf"]


def test_concurrent_pulls_wait_for_one_whole_pull(r2):
    import threading
    import time

    settings, s3 = r2
    d = settings.uploads_dir / "1" / "abc"
    for n in "1234":
        s3.objects[f"1/abc/slides/{n}.png"] = n.encode()
    real, calls, seen = s3.download_file, [], []

    def slow(bucket, key, filename):
        calls.append(key)
        time.sleep(0.05)
        real(bucket, key, filename)

    s3.download_file = slow

    def pull():
        blobstore.pull_dir(settings, d)
        seen.append(sorted(p.name for p in (d / "slides").iterdir()))

    threads = [threading.Thread(target=pull) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(calls) == 4  # pulled once, not once per caller
    assert seen == [["1.png", "2.png", "3.png", "4.png"]] * 4
    assert [p.name for p in d.parent.iterdir()] == ["abc"]  # no temp dir left


def test_failed_pull_leaves_nothing_behind(r2):
    settings, s3 = r2
    d = settings.uploads_dir / "1" / "abc"
    s3.objects.update({"1/abc/a": b"a", "1/abc/b": b"b"})
    real = s3.download_file

    def flaky(bucket, key, filename):
        if key.endswith("b"):
            raise OSError("boom")
        real(bucket, key, filename)

    s3.download_file = flaky
    with pytest.raises(OSError):
        blobstore.pull_dir(settings, d)
    assert not d.exists() and list(d.parent.iterdir()) == []
    s3.download_file = real
    blobstore.pull_dir(settings, d)  # a retry works
    assert (d / "b").read_bytes() == b"b"


def test_boto_client_config(settings, monkeypatch):
    seen = {}
    monkeypatch.setattr(blobstore.boto3, "client", lambda *a, **kw: seen.update(kw, a=a) or object())
    blobstore.set_client(None)
    s = settings.model_copy(
        update={
            "r2_bucket": "bkt",
            "r2_endpoint": "https://x.r2.cloudflarestorage.com",
            "r2_access_key_id": "id",
            "r2_secret_access_key": SecretStr("sec"),
        }
    )
    blobstore._s3(s)
    blobstore.set_client(None)
    assert seen["a"] == ("s3",) and seen["region_name"] == "auto"
    assert seen["endpoint_url"] == "https://x.r2.cloudflarestorage.com"
    assert seen["aws_secret_access_key"] == "sec"


def _upload(client, tmp_path):
    data = four_page_pdf(tmp_path / "s.pdf").read_bytes()
    s = client.post("/api/subjects", json={"name": "Physics"}).json()
    r = client.post(
        f"/api/subjects/{s['id']}/lectures",
        files={"file": ("a.pdf", io.BytesIO(data), "application/pdf")},
    )
    assert r.status_code == 201
    return s, r.json()


def test_upload_processing_serving_and_delete(r2, tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app

    settings, s3 = r2
    with TestClient(create_app(settings)) as client:
        _, lec = _upload(client, tmp_path)
        assert [k.split("/", 2)[2] for k in s3.objects] == ["source.pdf"]  # pushed on upload

        folder = next(settings.uploads_dir.glob("*/*"))
        shutil.rmtree(folder)  # a fresh container: the disk is gone
        from sqlalchemy.orm import sessionmaker

        from app.db import make_engine

        factory = sessionmaker(make_engine(settings.database_url), expire_on_commit=False)
        assert run_pending_jobs(factory, settings) == 1  # pulls the pdf, renders, pushes slides
        assert client.get(f"/api/lectures/{lec['id']}").json()["status"] == "ready"
        assert len([k for k in s3.objects if k.endswith(".png")]) == 8

        shutil.rmtree(folder)
        r = client.get(f"/api/lectures/{lec['id']}/slides/1/image")  # pulled back on demand
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG"

        assert client.delete(f"/api/lectures/{lec['id']}").status_code == 204
        assert s3.objects == {}


def test_delete_subject_cleans_remote(r2, tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app

    settings, s3 = r2
    with TestClient(create_app(settings)) as client:
        s, _ = _upload(client, tmp_path)
        assert len(s3.objects) == 1
        assert client.delete(f"/api/subjects/{s['id']}").status_code == 204
        assert s3.objects == {}
