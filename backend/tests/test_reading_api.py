from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.jobs.queue import run_pending_jobs
from app.main import create_app
from app.models import AiUsage
from app.services.slide_reading import set_ai_service
from tests.anthropic_fake import FakeAnthropic, make_service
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


def seed(client, **kw):
    return seed_ready_lecture(client.app.state.session_factory, client.app.state.settings, **kw)


def test_get_reading_numbers_and_estimate(api):
    lecture_id = seed(api, flagged=24, plain=2)
    body = api.get(f"/api/lectures/{lecture_id}/reading").json()
    assert body["configured"] is True
    assert (body["flagged"], body["read"], body["unread"]) == (24, 0, 24)
    assert 0.005 < float(body["estimated_cost_usd"]) < 0.02
    assert float(body["worst_case_cost_usd"]) > float(body["estimated_cost_usd"])
    assert body["budget"] == {"cap_usd": "5.0", "spent_usd": "0", "remaining_usd": "5.0"}
    assert body["job"] is None


def test_post_starts_job_and_second_post_conflicts(api):
    lecture_id = seed(api)
    url = f"/api/lectures/{lecture_id}/reading"
    res = api.post(url)
    assert res.status_code == 202
    assert res.json()["job"] == {
        "status": "queued",
        "progress": {"done": 0, "total": 3},
        "error": None,
        "result": None,
    }
    again = api.post(url)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "job_running"

    run_pending_jobs(api.app.state.session_factory, api.app.state.settings)
    done = api.get(url).json()
    assert done["job"]["status"] == "done"
    assert (done["read"], done["unread"]) == (3, 0)
    assert float(done["budget"]["spent_usd"]) > 0

    lecture = api.get(f"/api/lectures/{lecture_id}").json()
    assert lecture["vision_read_count"] == 3
    slides = api.get(f"/api/lectures/{lecture_id}/slides").json()
    assert slides[0]["vision_text"] and slides[0]["vision_description"]
    assert slides[0]["vision_error"] is None
    assert slides[3]["vision_text"] is None

    nothing = api.post(url)
    assert nothing.status_code == 409
    assert nothing.json()["error"]["code"] == "nothing_to_read"


def test_post_with_explicit_slides(api):
    lecture_id = seed(api)
    res = api.post(f"/api/lectures/{lecture_id}/reading", json={"slides": [2, 2]})
    assert res.status_code == 202
    assert res.json()["job"]["progress"]["total"] == 1


def test_post_unknown_slide_is_422(api):
    lecture_id = seed(api)
    res = api.post(f"/api/lectures/{lecture_id}/reading", json={"slides": [999]})
    assert res.status_code == 422
    err = res.json()["error"]
    assert err["code"] == "validation_error"
    assert "slides" in err["fields"]


def test_post_too_many_slides_is_422(api):
    lecture_id = seed(api)
    res = api.post(f"/api/lectures/{lecture_id}/reading", json={"slides": list(range(151))})
    assert res.status_code == 422
    assert "slides" in res.json()["error"]["fields"]


def test_post_on_processing_lecture(api):
    lecture_id = seed(api, status="processing")
    res = api.post(f"/api/lectures/{lecture_id}/reading")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "lecture_not_ready"


def test_post_without_key(client):
    lecture_id = seed(client)
    res = client.post(f"/api/lectures/{lecture_id}/reading")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "ai_not_configured"
    assert client.get(f"/api/lectures/{lecture_id}/reading").json()["configured"] is False


def test_post_over_budget(keyed):
    keyed.app_monthly_budget_usd = 0.001
    with TestClient(create_app(keyed)) as c:
        service = make_service(keyed, c.app.state.session_factory, FakeAnthropic())
        c.app.state.ai = service
        lecture_id = seed(c)
        res = c.post(f"/api/lectures/{lecture_id}/reading")
    assert res.status_code == 402
    assert res.json()["error"]["code"] == "budget_reached"
    message = res.json()["error"]["message"]
    assert message.startswith("This could cost up to $")
    assert message.endswith("is left of this month's $0.0010 AI budget.")


def test_post_with_budget_used_up(keyed):
    keyed.app_monthly_budget_usd = 0.5
    with TestClient(create_app(keyed)) as c:
        factory = c.app.state.session_factory
        service = make_service(keyed, factory, FakeAnthropic())
        c.app.state.ai = service
        lecture_id = seed(c)
        with factory() as db:
            from app.services.usage import record_usage
            from app.services.users import ensure_local_user

            user = ensure_local_user(db, keyed.user_monthly_budget_usd)
            record_usage(db, user_id=user.id, lecture_id=None, operation="seed",
                         model=keyed.anthropic_model, usage=None, latency_ms=0, status="ok")
            db.execute(AiUsage.__table__.update().values(cost_usd=Decimal("0.5")))
            db.commit()
        res = c.post(f"/api/lectures/{lecture_id}/reading")
    assert res.status_code == 402
    assert res.json()["error"]["message"] == (
        "This month's AI budget of $0.50 is used up. It resets on the 1st."
    )


def test_other_users_lecture_is_404(api):
    lecture_id = seed(api, other_user=True)
    url = f"/api/lectures/{lecture_id}/reading"
    assert api.get(url).status_code == 404
    assert api.post(url).status_code == 404
