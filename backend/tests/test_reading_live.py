from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.core.config import Settings
from app.jobs.queue import run_pending_jobs
from app.main import create_app
from app.models import AiUsage
from app.models.slide import Slide

pytestmark = [pytest.mark.live, pytest.mark.real_pdf]

LINEAR = Path(__file__).parent / "fixtures" / "private" / "LinearRegression_NQ2k25.pdf"

if not LINEAR.exists():
    pytest.skip("private lecture PDFs not present", allow_module_level=True)


def test_live_reading_two_slides_then_cache(tmp_path, request):
    # `-m real_pdf` replaces the default `not live`, so only run when live was asked for
    if "live" not in (request.config.getoption("markexpr") or ""):
        pytest.skip("spends real credit; run with -m live")
    real = Settings()  # reads backend/.env; the key is never printed
    if real.anthropic_api_key is None:
        pytest.skip("no ANTHROPIC_API_KEY in backend/.env")
    settings = real.model_copy(
        update={
            "database_url": f"sqlite:///{tmp_path}/live.db",
            "uploads_dir": tmp_path / "uploads",
            "jobs_worker_enabled": False,
        }
    )
    with TestClient(create_app(settings)) as client:
        factory = client.app.state.session_factory
        subject_id = client.post("/api/subjects", json={"name": "ML"}).json()["id"]
        response = client.post(
            f"/api/subjects/{subject_id}/lectures",
            files={"file": (LINEAR.name, LINEAR.read_bytes(), "application/pdf")},
        )
        assert response.status_code == 201, response.text
        lecture_id = response.json()["id"]
        run_pending_jobs(factory, settings)
        detail = client.get(f"/api/lectures/{lecture_id}").json()
        assert detail["status"] == "ready", detail["error"]

        slides = client.get(f"/api/lectures/{lecture_id}/slides").json()
        numbers = [s["number"] for s in slides if s["needs_vision"]][:2]
        assert len(numbers) == 2

        response = client.post(f"/api/lectures/{lecture_id}/reading", json={"slides": numbers})
        assert response.status_code == 202, response.text
        run_pending_jobs(factory, settings)

        by_number = {
            s["number"]: s for s in client.get(f"/api/lectures/{lecture_id}/slides").json()
        }
        for n in numbers:
            assert by_number[n]["vision_text"], f"slide {n} not read"
            assert by_number[n]["vision_error"] is None

        with factory() as db:
            rows = db.scalars(select(AiUsage)).all()
            tokens = [(r.input_tokens, r.output_tokens) for r in rows]
            total = sum((r.cost_usd for r in rows), Decimal(0))
        print(f"live usage: tokens(in,out)={tokens} cost=${total}")
        assert len(rows) == 2
        assert all(r.status == "ok" for r in rows)
        assert Decimal(0) < total < Decimal("0.002")

        # clear the readings, ask again: the cache should fill them back in for free
        with factory() as db:
            db.execute(
                update(Slide)
                .where(Slide.lecture_id == lecture_id, Slide.number.in_(numbers))
                .values(vision_text=None, vision_description=None)
            )
            db.commit()
        response = client.post(f"/api/lectures/{lecture_id}/reading", json={"slides": numbers})
        assert response.status_code == 202, response.text
        run_pending_jobs(factory, settings)

        with factory() as db:
            assert db.scalar(select(func.count()).select_from(AiUsage)) == 2
        again = {
            s["number"]: s for s in client.get(f"/api/lectures/{lecture_id}/slides").json()
        }
        for n in numbers:
            assert again[n]["vision_text"]
