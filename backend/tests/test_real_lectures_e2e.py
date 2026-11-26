import time
from pathlib import Path

import pytest

from app.jobs.queue import run_pending_jobs
from app.models.lecture import Lecture
from app.services.storage import lecture_dir, slide_image_path

pytestmark = pytest.mark.real_pdf

PRIVATE = Path(__file__).parent / "fixtures" / "private"
LINEAR = PRIVATE / "LinearRegression_NQ2k25.pdf"
CLASSIFICATION = PRIVATE / "ClassificationLR.pdf"

if not (LINEAR.exists() and CLASSIFICATION.exists()):
    pytest.skip("private lecture PDFs not present", allow_module_level=True)


def _upload(client, subject_id: int, path: Path) -> int:
    response = client.post(
        f"/api/subjects/{subject_id}/lectures",
        files={"file": (path.name, path.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_real_lectures_end_to_end(client, settings):
    subject_id = client.post("/api/subjects", json={"name": "ML"}).json()["id"]
    linear_id = _upload(client, subject_id, LINEAR)
    classification_id = _upload(client, subject_id, CLASSIFICATION)

    factory = client.app.state.session_factory
    started = time.perf_counter()
    run_pending_jobs(factory, settings)
    elapsed = time.perf_counter() - started
    print(f"\nprocessing time: {elapsed:.2f}s")
    assert elapsed < 30

    expected = [
        (linear_id, 35, 20, 27),
        (classification_id, 60, 19, 28),
    ]
    for lecture_id, pages, low, high in expected:
        detail = client.get(f"/api/lectures/{lecture_id}").json()
        assert detail["status"] == "ready", detail["error"]
        assert detail["page_count"] == pages
        print(f"lecture {lecture_id}: needs_vision_count={detail['needs_vision_count']}")
        assert low <= detail["needs_vision_count"] <= high

        slides = client.get(f"/api/lectures/{lecture_id}/slides").json()
        assert [s["number"] for s in slides] == list(range(1, pages + 1))
        assert all(s["has_image"] for s in slides)

        with factory() as db:
            lecture = db.get(Lecture, lecture_id)
            directory = lecture_dir(settings.uploads_dir, lecture.user_id, lecture.storage_key)
        for slide in slides:
            for size in ("full", "thumb"):
                assert slide_image_path(directory, slide["number"], size).is_file()

        flagged = {s["number"] for s in slides if s["needs_vision"]}
        assert len(flagged) == detail["needs_vision_count"]
        warned = {w["slide"] for w in detail["warnings"] if w["code"] == "needs_vision"}
        assert flagged <= warned
