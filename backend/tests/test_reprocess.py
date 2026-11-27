import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select

from app.jobs.queue import run_pending_jobs
from app.main import create_app
from app.models import AiUsage, Job, Lecture, Slide
from app.services.slide_reading import set_ai_service
from tests.anthropic_fake import FakeAnthropic, make_service
from tests.lecture_seed import four_page_pdf, seed_lecture
from tests.reading_seed import seed_ready_lecture


@pytest.fixture
def keyed(settings):
    return settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})


@pytest.fixture
def api(keyed):
    fake = FakeAnthropic()
    with TestClient(create_app(keyed)) as c:
        service = make_service(keyed, c.app.state.session_factory, fake)
        c.app.state.ai = service
        set_ai_service(service)
        c.fake = fake
        yield c


def _run(client):
    run_pending_jobs(client.app.state.session_factory, client.app.state.settings)


def _read_lecture(client, tmp_path) -> int:
    """A real extracted lecture whose two flagged slides were read by (fake) Claude."""
    factory, settings = client.app.state.session_factory, client.app.state.settings
    lecture_id, _ = seed_lecture(factory, settings, four_page_pdf(tmp_path / "a.pdf"))
    _run(client)
    assert client.post(f"/api/lectures/{lecture_id}/reading").status_code == 202
    _run(client)
    return lecture_id


def _slides(client, lecture_id):
    with client.app.state.session_factory() as db:
        return list(
            db.scalars(select(Slide).where(Slide.lecture_id == lecture_id).order_by(Slide.number))
        )


def _usage_rows(client) -> int:
    with client.app.state.session_factory() as db:
        return db.scalar(select(func.count()).select_from(AiUsage))


def test_reprocess_restores_readings_for_free(api, tmp_path):
    lecture_id = _read_lecture(api, tmp_path)
    before = [s.vision_text for s in _slides(api, lecture_id)]
    assert before[1] and before[2] and before[0] is None
    calls, usage = api.fake.calls, _usage_rows(api)
    assert calls == 2 and usage == 2

    res = api.post(f"/api/lectures/{lecture_id}/reprocess")
    assert res.status_code == 202
    assert res.json()["status"] == "queued"
    assert res.json()["error"] is None
    _run(api)

    lecture = api.get(f"/api/lectures/{lecture_id}").json()
    assert lecture["status"] == "ready"
    assert lecture["vision_read_count"] == 2
    slides = _slides(api, lecture_id)
    assert [s.vision_text for s in slides] == before
    assert slides[1].vision_description
    assert all(s.vision_error is None for s in slides)
    assert api.fake.calls == calls
    assert _usage_rows(api) == usage


def test_reprocess_keeps_readings_when_cache_is_gone(api, tmp_path):
    lecture_id = _read_lecture(api, tmp_path)
    before = [s.vision_text for s in _slides(api, lecture_id)]
    with api.app.state.session_factory() as db:
        from app.models import GenerationCache

        for row in db.scalars(select(GenerationCache)):
            db.delete(row)
        db.commit()
    api.post(f"/api/lectures/{lecture_id}/reprocess")
    _run(api)
    assert [s.vision_text for s in _slides(api, lecture_id)] == before
    assert api.fake.calls == 2


def test_reprocess_without_cache_or_reading_leaves_slides_unread(api, tmp_path):
    lecture_id = _read_lecture(api, tmp_path)
    with api.app.state.session_factory() as db:
        from sqlalchemy import update

        from app.models import GenerationCache

        for row in db.scalars(select(GenerationCache)):
            db.delete(row)
        db.execute(update(Slide).values(vision_text=None, vision_description=None))
        db.commit()
    api.post(f"/api/lectures/{lecture_id}/reprocess")
    _run(api)
    assert [s.vision_text for s in _slides(api, lecture_id)] == [None] * 4
    assert api.fake.calls == 2


def test_reprocess_keeps_readings_after_a_prompt_version_change(api, tmp_path, monkeypatch):
    lecture_id = _read_lecture(api, tmp_path)
    before = [(s.vision_text, s.vision_description) for s in _slides(api, lecture_id)]
    calls, usage = api.fake.calls, _usage_rows(api)
    monkeypatch.setattr("app.services.slide_reading.PROMPT_VERSION", "slide-vision-v99")
    api.post(f"/api/lectures/{lecture_id}/reprocess")
    _run(api)
    slides = _slides(api, lecture_id)
    assert [(s.vision_text, s.vision_description) for s in slides] == before
    assert all(s.vision_error is None for s in slides)
    assert api.get(f"/api/lectures/{lecture_id}").json()["vision_read_count"] == 2
    assert api.fake.calls == calls == 2
    assert _usage_rows(api) == usage


def test_reprocess_clears_a_failed_lecture(api, tmp_path):
    lecture_id = _read_lecture(api, tmp_path)
    with api.app.state.session_factory() as db:
        lecture = db.get(Lecture, lecture_id)
        lecture.status, lecture.error = "failed", "We couldn't read this PDF."
        db.commit()
    res = api.post(f"/api/lectures/{lecture_id}/reprocess")
    assert res.status_code == 202
    assert (res.json()["status"], res.json()["error"]) == ("queued", None)
    _run(api)
    assert api.get(f"/api/lectures/{lecture_id}").json()["status"] == "ready"


def test_reprocess_notifies_the_worker(api, tmp_path):
    lecture_id = _read_lecture(api, tmp_path)
    notified = []

    class Spy:
        def notify(self):
            notified.append(True)

    api.app.state.job_worker = Spy()
    api.post(f"/api/lectures/{lecture_id}/reprocess")
    assert notified == [True]


def _busy(client, lecture_id, *, status=None, job_type=None, job_status=None):
    with client.app.state.session_factory() as db:
        lecture = db.get(Lecture, lecture_id)
        if status:
            lecture.status = status
        if job_type:
            db.add(
                Job(
                    user_id=lecture.user_id,
                    type=job_type,
                    status=job_status,
                    lecture_id=lecture_id,
                    payload={},
                )
            )
        db.commit()


@pytest.mark.parametrize(
    ("status", "job_type", "job_status"),
    [
        ("queued", "extract_lecture", "queued"),
        ("processing", "extract_lecture", "running"),
        ("ready", "read_slides", "queued"),
        ("ready", "read_slides", "running"),
        ("processing", None, None),
    ],
)
def test_reprocess_rejected_while_busy(api, status, job_type, job_status):
    lecture_id = seed_ready_lecture(api.app.state.session_factory, api.app.state.settings)
    _busy(api, lecture_id, status=status, job_type=job_type, job_status=job_status)
    res = api.post(f"/api/lectures/{lecture_id}/reprocess")
    assert res.status_code == 409
    assert res.json()["error"] == {
        "code": "job_running",
        "message": "This lecture already has work in progress.",
    }
    with api.app.state.session_factory() as db:
        assert db.get(Lecture, lecture_id).status == status


def test_reprocess_other_user_404(api):
    lecture_id = seed_ready_lecture(
        api.app.state.session_factory, api.app.state.settings, other_user=True
    )
    res = api.post(f"/api/lectures/{lecture_id}/reprocess")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_found"
