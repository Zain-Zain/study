import pytest
from sqlalchemy import func, select, text

from app.models import Chunk, Lecture, Slide, Subject, User
from app.retrieval.embed import embed, set_embedder
from app.retrieval.index import MAX_CHARS, chunk_text, ensure_indexed, reindex_lecture
from app.retrieval.search import fts_query, rrf, search
from tests.conftest import on_postgres


def make_user(db, email):
    user = User(email=email, monthly_budget_usd=1.0)
    db.add(user)
    db.flush()
    return user


def make_lecture(db, user, slides, *, title="L", subject=None, status="ready"):
    if subject is None:
        subject = Subject(user_id=user.id, name=f"s{user.id}{title}", name_key=f"{user.id}{title}")
        db.add(subject)
        db.flush()
    lecture = Lecture(
        user_id=user.id, subject_id=subject.id, title=title, original_filename="l.pdf",
        sha256=f"{user.id}{title}", storage_key="k", size_bytes=1, page_count=len(slides),
        status=status,
    )
    db.add(lecture)
    db.flush()
    for n, body in enumerate(slides, 1):
        db.add(Slide(user_id=user.id, lecture_id=lecture.id, number=n, text=body,
                     char_count=len(body), image_coverage=0.0))
    db.commit()
    return lecture


@pytest.fixture
def user(db):
    return make_user(db, "a@example.com")


def test_chunk_text_splits_long_text():
    assert chunk_text("") == []
    assert chunk_text("a\n\nb") == ["a\n\nb"]
    pieces = chunk_text("\n\n".join(["x" * 1000] * 3))
    assert len(pieces) == 3 and all(len(p) <= MAX_CHARS for p in pieces)
    pieces = chunk_text("y" * 3200)
    assert [len(p) for p in pieces] == [1500, 1500, 200]


def test_reindex_replaces_old_chunks(db, user):
    lecture = make_lecture(db, user, ["alpha beta", "gamma delta"])
    assert reindex_lecture(db, lecture.id) == 2
    db.execute(text("UPDATE slides SET text = 'omega' WHERE number = 2"))
    db.commit()
    assert reindex_lecture(db, lecture.id) == 2
    texts = set(db.scalars(select(Chunk.text)))
    assert texts == {"alpha beta", "omega"}
    if db.get_bind().dialect.name == "sqlite":
        assert db.execute(text("SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'gamma'")).scalar() == 0


def test_bm25_finds_exact_term(db, user):
    lecture = make_lecture(db, user, ["intro to things", "the eigenvalue decomposition", "misc"])
    reindex_lecture(db, lecture.id)
    set_embedder(lambda texts: [[0.0] * 4 for _ in texts])  # vectors carry no signal
    hits = search(db, user, "eigenvalue")
    assert hits[0].slide == 2 and hits[0].lecture_title == "L"


def test_vector_ranks_semantic_pair(db, user):
    vectors = {"car": [1.0, 0.0], "automobile": [0.9, 0.1], "banana": [0.0, 1.0]}
    set_embedder(lambda texts: [vectors[t] for t in texts])
    lecture = make_lecture(db, user, ["automobile", "banana"])
    reindex_lecture(db, lecture.id)
    hits = search(db, user, "car")  # no keyword overlap with either slide
    assert [h.slide for h in hits] == [1, 2]


def test_rrf_order():
    merged = rrf([[1, 2, 3], [3, 1]])
    assert [i for i, _ in merged] == [1, 3, 2]
    assert merged[0][1] == pytest.approx(1 / 61 + 1 / 62)


def test_scope_filters_and_other_users(db, user):
    other = make_user(db, "b@example.com")
    one = make_lecture(db, user, ["shared topic"], title="one")
    two = make_lecture(db, user, ["shared topic"], title="two")
    theirs = make_lecture(db, other, ["shared topic"], title="theirs")
    for lec in (one, two, theirs):
        reindex_lecture(db, lec.id)
    assert {h.lecture_id for h in search(db, user, "shared")} == {one.id, two.id}
    assert {h.lecture_id for h in search(db, user, "shared", lecture_id=two.id)} == {two.id}
    assert {h.lecture_id for h in search(db, user, "shared", subject_id=one.subject_id)} == {one.id}
    assert {h.lecture_id for h in search(db, other, "shared")} == {theirs.id}


def test_deleting_lecture_removes_chunks_and_fts(db, user):
    lecture = make_lecture(db, user, ["unique word zebra"])
    reindex_lecture(db, lecture.id)
    db.delete(lecture)
    db.commit()
    assert db.scalar(select(func.count()).select_from(Chunk)) == 0
    if db.get_bind().dialect.name == "sqlite":
        assert db.execute(text("SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'zebra'")).scalar() == 0


def test_embedder_failure_falls_back_to_bm25(db, user):
    def boom(texts):
        raise RuntimeError("no model")

    set_embedder(boom)
    assert embed(["x"]) == [None]
    lecture = make_lecture(db, user, ["mitochondria powerhouse"])
    reindex_lecture(db, lecture.id)
    assert db.scalar(select(Chunk.embedding)) is None
    assert [h.slide for h in search(db, user, "mitochondria")] == [1]


def test_ensure_indexed_backfills_ready_lectures_only(db, user):
    ready = make_lecture(db, user, ["backfill me"], title="r")
    make_lecture(db, user, ["not ready"], title="q", status="processing")
    ensure_indexed(db, user)
    assert set(db.scalars(select(Chunk.lecture_id))) == {ready.id}


@pytest.mark.parametrize("query", ['"a" OR NOT(', "", "***", "AND OR NOT", "x'; DROP TABLE chunks;--"])
def test_hostile_queries_do_not_raise(db, user, query):
    reindex_lecture(db, make_lecture(db, user, ["something"]).id)
    search(db, user, query)


def test_fts_query_shape():
    assert fts_query('a "Foo" b2-c') == '"foo" OR "b2"'


def test_ensure_indexed_does_not_retry_an_empty_lecture(db, user):
    lecture = make_lecture(db, user, [""])
    calls = []
    real = reindex_lecture
    from app.retrieval import index

    index.reindex_lecture = lambda d, i: (calls.append(i), real(d, i))[1]
    try:
        ensure_indexed(db, user)
        ensure_indexed(db, user)
    finally:
        index.reindex_lecture = real
    assert calls == [lecture.id]


@on_postgres
def test_postgres_keyword_search_finds_exact_term_and_survives_operators(db, user):
    lecture = make_lecture(db, user, ["mitochondria make energy", "the golgi packages proteins"])
    reindex_lecture(db, lecture.id)
    from app.retrieval.search import _keyword_ids

    ids = _keyword_ids(db, user, fts_query("golgi"), None, None)
    assert [db.get(Chunk, i).slide_number for i in ids] == [2]
    assert search(db, user, '"a" OR NOT(')  # must not raise
