import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.ai.service import AnthropicService
from app.core.config import Settings
from app.db import make_engine, run_migrations
from app.models import AiUsage, Lecture, Slide, Subject
from app.retrieval.embed import set_embedder
from app.services import assistant as service
from app.services.users import ensure_local_user

pytestmark = pytest.mark.live

SLIDES = [
    "Binary search\n- finds a target in a sorted array\n- compare the target with the middle element",
    "Complexity\n- each step halves the range\n- worst case is O(log n) comparisons",
    "Requirements\n- the array must already be sorted\n- sorting first costs O(n log n)",
]


def test_live_assistant_answer(tmp_path):
    set_embedder(lambda texts: [None] * len(texts))  # keyword search only, no model download
    real = Settings()  # reads backend/.env; the key is never printed
    if real.anthropic_api_key is None:
        pytest.skip("no ANTHROPIC_API_KEY in backend/.env")
    settings = real.model_copy(update={"database_url": f"sqlite:///{tmp_path}/live.db"})
    run_migrations(settings.database_url)
    engine = make_engine(settings.database_url)
    factory = sessionmaker(engine, expire_on_commit=False)
    try:
        ai = AnthropicService(settings, factory)
        assert ai.configured
        with factory() as db:
            user = ensure_local_user(db, settings.user_monthly_budget_usd)
            subject = Subject(user_id=user.id, name="CS", name_key="cs")
            db.add(subject)
            db.flush()
            lecture = Lecture(user_id=user.id, subject_id=subject.id, title="Searching",
                              original_filename="l.pdf", sha256="x", storage_key="k",
                              size_bytes=1, page_count=3, status="ready")
            db.add(lecture)
            db.flush()
            for n, body in enumerate(SLIDES, 1):
                db.add(Slide(user_id=user.id, lecture_id=lecture.id, number=n, text=body,
                             char_count=len(body), image_coverage=0.0))
            db.commit()
            conv = service.create_conversation(db, user, "", None, None)
            answer = service.start_answer(db, ai, user, conv, "Why must the array be sorted?")
            text = "".join(answer.stream)
            cleaned, citations, removed = service.clean_citations(text, answer.hits)
        with factory() as fresh:
            row = fresh.scalars(select(AiUsage)).one()
        print(f"live usage: in={row.input_tokens} out={row.output_tokens} cost=${row.cost_usd}")
        print(f"answer: {cleaned!r}\ncitations={citations} removed={removed}")
        assert cleaned and row.operation == "assistant"
    finally:
        set_embedder(None)
        engine.dispose()
