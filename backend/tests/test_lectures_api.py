import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.jobs.queue import run_pending_jobs
from app.main import create_app
from app.models import Lecture, Subject, User
from tests.lecture_seed import four_page_pdf
from tests.pdf_factory import blank_page, make_encrypted_pdf, make_pdf


@pytest.fixture
def pdf_bytes(tmp_path):
    return four_page_pdf(tmp_path / "src.pdf").read_bytes()


def make_subject(client, name="ML"):
    return client.post("/api/subjects", json={"name": name}).json()["id"]


def upload(client, subject_id, data, filename="Intro to ML.pdf", **form):
    return client.post(
        f"/api/subjects/{subject_id}/lectures",
        files={"file": (filename, io.BytesIO(data), "application/pdf")},
        data=form,
    )


def process(client):
    app = client.app
    run_pending_jobs(app.state.session_factory, app.state.settings)


def uploaded_files(settings):
    return sorted(p for p in settings.uploads_dir.rglob("*") if p.is_file())


def other_user_lecture(settings):
    from sqlalchemy import create_engine

    engine = create_engine(settings.database_url)
    with Session(engine) as db:
        other = User(email="other@example.test", is_local=False, monthly_budget_usd=0.25)
        db.add(other)
        db.flush()
        subject = Subject(user_id=other.id, name="Secret", name_key="secret")
        db.add(subject)
        db.flush()
        lecture = Lecture(
            user_id=other.id,
            subject_id=subject.id,
            title="Theirs",
            original_filename="t.pdf",
            sha256="a" * 64,
            storage_key="b" * 32,
            size_bytes=1,
            page_count=1,
            status="ready",
        )
        db.add(lecture)
        db.commit()
        return lecture.id


def test_upload_then_process(client, settings, pdf_bytes):
    sid = make_subject(client)
    r = upload(client, sid, pdf_bytes)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "queued"
    assert body["reused"] is False
    assert body["title"] == "Intro to ML"
    assert body["original_filename"] == "Intro to ML.pdf"
    assert body["subject_id"] == sid
    assert body["size_bytes"] == len(pdf_bytes)
    assert body["page_count"] == 4
    assert body["progress"] is not None and body["progress"]["done"] == 0
    sources = list(settings.uploads_dir.glob("*/*/source.pdf"))
    assert len(sources) == 1 and sources[0].read_bytes() == pdf_bytes

    process(client)
    got = client.get(f"/api/lectures/{body['id']}").json()
    assert got["status"] == "ready"
    assert got["page_count"] == 4
    assert got["needs_vision_count"] >= 2
    assert got["progress"] is None
    assert got["warnings"] == [] or all("code" in w for w in got["warnings"])


def test_custom_title_is_trimmed(client, pdf_bytes):
    sid = make_subject(client)
    r = upload(client, sid, pdf_bytes, title="  Week 1  ")
    assert r.json()["title"] == "Week 1"


def test_duplicate_upload_reuses_lecture(client, settings, pdf_bytes):
    a, b = make_subject(client, "A"), make_subject(client, "B")
    first = upload(client, a, pdf_bytes).json()
    for sid in (a, b):
        r = upload(client, sid, pdf_bytes, filename="again.pdf")
        assert r.status_code == 200
        body = r.json()
        assert body["reused"] is True
        assert body["id"] == first["id"]
        assert body["subject_id"] == a
    assert len(list(settings.uploads_dir.rglob("source.pdf"))) == 1
    assert list((settings.uploads_dir / "tmp").iterdir()) == []


def test_reupload_of_failed_lecture_requeues(client, settings, pdf_bytes):
    sid = make_subject(client)
    first = upload(client, sid, pdf_bytes).json()
    with client.app.state.session_factory() as db:
        lecture = db.get(Lecture, first["id"])
        lecture.status = "failed"
        lecture.error = "boom"
        db.commit()
    r = upload(client, sid, pdf_bytes)
    assert r.status_code == 200
    body = r.json()
    assert body["reused"] is True and body["status"] == "queued" and body["error"] is None
    process(client)
    assert client.get(f"/api/lectures/{first['id']}").json()["status"] == "ready"


@pytest.fixture
def bad_cases(tmp_path):
    garbage = b"%PDF-1.7\n" + b"\x00garbage" * 50
    encrypted = make_encrypted_pdf(tmp_path / "enc.pdf").read_bytes()
    three = make_pdf(tmp_path / "three.pdf", [blank_page()] * 3).read_bytes()
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    return {
        "png": (png, {}, 415, "not_a_pdf"),
        "empty": (b"", {}, 415, "not_a_pdf"),
        "garbage": (garbage, {}, 422, "unreadable_pdf"),
        "encrypted": (encrypted, {}, 422, "encrypted_pdf"),
        "pages": (three, {"max_pdf_pages": 2}, 422, "too_many_pages"),
        "large": (three, {"max_upload_bytes": 1000}, 413, "file_too_large"),
    }


@pytest.mark.parametrize("case", ["png", "empty", "garbage", "encrypted", "pages", "large"])
def test_upload_errors_leave_nothing_behind(case, bad_cases, settings):
    data, overrides, status, code = bad_cases[case]
    custom = settings.model_copy(update=overrides)
    with TestClient(create_app(custom)) as client:
        sid = make_subject(client)
        r = upload(client, sid, data)
        assert r.status_code == status
        assert r.json()["error"]["code"] == code
        with client.app.state.session_factory() as db:
            assert db.scalar(select(func.count()).select_from(Lecture)) == 0
    assert uploaded_files(settings) == []
    tmp = settings.uploads_dir / "tmp"
    assert not tmp.exists() or list(tmp.iterdir()) == []


def test_too_large_message_matches_default_limit(client, settings):
    sid = make_subject(client)
    big = b"%PDF-" + b"0" * (settings.max_upload_bytes + 10)
    r = upload(client, sid, big)
    assert r.status_code == 413
    assert r.json()["error"] == {
        "code": "file_too_large",
        "message": "PDFs can be at most 25 MB.",
    }


def test_declared_oversize_body_rejected_before_parsing(settings):
    custom = settings.model_copy(update={"max_upload_bytes": 1000})
    with TestClient(create_app(custom)) as client:
        sid = make_subject(client)
        r = client.post(
            f"/api/subjects/{sid}/lectures",
            content=b"x" * (1024 * 1024 + 2000),
            headers={"content-type": "multipart/form-data; boundary=zzz"},
        )
        assert r.status_code == 413
        assert r.json()["error"]["code"] == "file_too_large"
    assert uploaded_files(settings) == []


def test_missing_file_field(client):
    sid = make_subject(client)
    r = client.post(f"/api/subjects/{sid}/lectures", data={"title": "x"})
    assert r.status_code == 422
    assert "file" in r.json()["error"]["fields"]


def test_filename_path_is_ignored(client, settings, pdf_bytes):
    sid = make_subject(client)
    r = upload(client, sid, pdf_bytes, filename="../../evil.pdf")
    assert r.status_code == 201
    assert r.json()["original_filename"] == "evil.pdf"
    assert list(settings.uploads_dir.parent.rglob("evil.pdf")) == []
    names = {p.name for p in uploaded_files(settings)}
    assert names == {"source.pdf"}


def test_unknown_or_foreign_subject_404(client, settings, pdf_bytes):
    assert upload(client, 9999, pdf_bytes).status_code == 404
    other_user_lecture(settings)
    with client.app.state.session_factory() as db:
        foreign = db.scalars(select(Subject).where(Subject.name == "Secret")).one().id
    r = upload(client, foreign, pdf_bytes)
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert client.get(f"/api/subjects/{foreign}").status_code == 404
    assert client.get(f"/api/subjects/{foreign}/lectures").status_code == 404
    assert uploaded_files(settings) == []


def test_list_lectures_newest_first(client, tmp_path):
    sid = make_subject(client)
    ids = []
    for i in range(3):
        data = make_pdf(tmp_path / f"{i}.pdf", [blank_page()] * (i + 1)).read_bytes()
        ids.append(upload(client, sid, data, filename=f"l{i}.pdf").json()["id"])
    listed = client.get(f"/api/subjects/{sid}/lectures").json()
    assert [x["id"] for x in listed] == ids[::-1]
    assert all("warnings" not in x for x in listed)
    assert all(x["progress"] is not None for x in listed)
    process(client)
    listed = client.get(f"/api/subjects/{sid}/lectures").json()
    assert all(x["status"] == "ready" and x["progress"] is None for x in listed)


def test_get_subject_returns_it(client):
    sid = make_subject(client)
    assert client.get(f"/api/subjects/{sid}").json()["name"] == "ML"


def test_slides_and_images(client, pdf_bytes):
    sid = make_subject(client)
    lid = upload(client, sid, pdf_bytes).json()["id"]
    process(client)
    slides = client.get(f"/api/lectures/{lid}/slides").json()
    assert [s["number"] for s in slides] == [1, 2, 3, 4]
    first = slides[0]
    assert first["blocks"][0]["type"] == "heading"
    assert "Linear regression basics" in first["text"]
    assert set(first) >= {
        "number", "text", "blocks", "char_count", "image_coverage",
        "needs_vision", "has_image", "vision_text",
    }
    for size in ("thumb", "full"):
        r = client.get(f"/api/lectures/{lid}/slides/1/image", params={"size": size})
        assert r.status_code == 200
        assert r.headers["content-type"] == "image/png"
        assert r.headers["cache-control"] == "private, max-age=3600"
        assert r.content.startswith(b"\x89PNG")
    assert client.get(f"/api/lectures/{lid}/slides/1/image").status_code == 200
    assert (
        client.get(f"/api/lectures/{lid}/slides/1/image", params={"size": "big"}).status_code
        == 422
    )
    r = client.get(f"/api/lectures/{lid}/slides/99/image")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_image_404_when_file_missing(client, settings, pdf_bytes):
    sid = make_subject(client)
    lid = upload(client, sid, pdf_bytes).json()["id"]
    process(client)
    for png in settings.uploads_dir.rglob("001*.png"):
        png.unlink()
    r = client.get(f"/api/lectures/{lid}/slides/1/image")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_foreign_lecture_everything_404(client, settings):
    lid = other_user_lecture(settings)
    paths = [
        ("get", f"/api/lectures/{lid}", None),
        ("patch", f"/api/lectures/{lid}", {"title": "mine"}),
        ("delete", f"/api/lectures/{lid}", None),
        ("get", f"/api/lectures/{lid}/slides", None),
        ("get", f"/api/lectures/{lid}/slides/1/image", None),
    ]
    for method, url, body in paths:
        r = getattr(client, method)(url, **({"json": body} if body else {}))
        assert r.status_code == 404, (method, url)
        assert r.json()["error"]["code"] == "not_found"


def test_rename_lecture(client, pdf_bytes):
    sid = make_subject(client)
    lid = upload(client, sid, pdf_bytes).json()["id"]
    r = client.patch(f"/api/lectures/{lid}", json={"title": "  Renamed  "})
    assert r.status_code == 200 and r.json()["title"] == "Renamed"
    for bad in ["", "   ", "x" * 201]:
        r = client.patch(f"/api/lectures/{lid}", json={"title": bad})
        assert r.status_code == 422
        assert "title" in r.json()["error"]["fields"]


def test_delete_lecture_removes_files(client, settings, pdf_bytes):
    sid = make_subject(client)
    lid = upload(client, sid, pdf_bytes).json()["id"]
    process(client)
    folders = [p.parent for p in settings.uploads_dir.glob("*/*/source.pdf")]
    assert len(folders) == 1 and folders[0].exists()
    r = client.delete(f"/api/lectures/{lid}")
    assert r.status_code == 204 and r.content == b""
    assert not folders[0].exists()
    assert client.get(f"/api/lectures/{lid}").status_code == 404


def test_streamed_oversize_body_without_content_length_rejected(settings):
    custom = settings.model_copy(update={"max_upload_bytes": 1000})

    def body():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    with TestClient(create_app(custom)) as client:
        sid = make_subject(client)
        request = client.build_request(
            "POST",
            f"/api/subjects/{sid}/lectures",
            content=body(),
            headers={"content-type": "multipart/form-data; boundary=zzz"},
        )
        assert "content-length" not in request.headers
        r = client.send(request)
        assert r.status_code == 413
        assert r.json()["error"]["code"] == "file_too_large"
    assert uploaded_files(settings) == []


def test_concurrent_duplicate_returns_existing_lecture(client, settings, pdf_bytes, monkeypatch):
    from app.services import lectures as service

    sid = make_subject(client)
    first = upload(client, sid, pdf_bytes).json()
    real = service._existing
    calls = []

    def blind_once(*args, **kwargs):
        calls.append(1)
        return None if len(calls) == 1 else real(*args, **kwargs)

    monkeypatch.setattr(service, "_existing", blind_once)
    r = upload(client, sid, pdf_bytes)
    assert r.status_code == 200
    assert r.json()["reused"] is True and r.json()["id"] == first["id"]
    assert len(calls) == 2
    assert len(list(settings.uploads_dir.rglob("source.pdf"))) == 1
    assert len([p for p in settings.uploads_dir.glob("*/*") if p.is_dir()]) == 1
    assert list((settings.uploads_dir / "tmp").iterdir()) == []


def test_commit_failure_cleans_up_files(client, settings, pdf_bytes, monkeypatch):
    sid = make_subject(client)

    def boom(self):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(Session, "commit", boom)
    with pytest.raises(RuntimeError, match="disk on fire"):
        upload(client, sid, pdf_bytes)
    monkeypatch.undo()
    assert uploaded_files(settings) == []
    assert [p for p in settings.uploads_dir.glob("*/*") if p.is_dir() and p.name != "tmp"] == []
    assert list((settings.uploads_dir / "tmp").iterdir()) == []
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Lecture)) == 0
