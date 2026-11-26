import pytest


def test_create_list_rename_delete(client):
    r = client.post("/api/subjects", json={"name": "  Operating Systems  "})
    assert r.status_code == 201
    s = r.json()
    assert s["name"] == "Operating Systems"
    assert [x["name"] for x in client.get("/api/subjects").json()] == ["Operating Systems"]
    r = client.patch(f"/api/subjects/{s['id']}", json={"name": "OS"})
    assert r.status_code == 200 and r.json()["name"] == "OS"
    r = client.delete(f"/api/subjects/{s['id']}")
    assert r.status_code == 204 and r.content == b""
    assert client.get("/api/subjects").json() == []


def test_list_is_sorted_case_insensitively(client):
    for n in ["databases", "Algorithms", "compilers"]:
        client.post("/api/subjects", json={"name": n})
    names = [x["name"] for x in client.get("/api/subjects").json()]
    assert names == ["Algorithms", "compilers", "databases"]


def test_duplicate_name_case_insensitive_is_409(client):
    client.post("/api/subjects", json={"name": "Biology"})
    r = client.post("/api/subjects", json={"name": " biology "})
    assert r.status_code == 409 and r.json()["error"]["code"] == "subject_exists"


def test_rename_to_existing_name_is_409(client):
    client.post("/api/subjects", json={"name": "A"})
    b = client.post("/api/subjects", json={"name": "B"}).json()
    assert client.patch(f"/api/subjects/{b['id']}", json={"name": "a"}).status_code == 409


def test_rename_same_subject_change_case_is_allowed(client):
    s = client.post("/api/subjects", json={"name": "biology"}).json()
    r = client.patch(f"/api/subjects/{s['id']}", json={"name": "Biology"})
    assert r.status_code == 200 and r.json()["name"] == "Biology"


def test_blank_and_too_long_names_are_422(client):
    for bad in ["", "   ", "x" * 121]:
        r = client.post("/api/subjects", json={"name": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert client.post("/api/subjects", json={"name": "x" * 120}).status_code == 201


def test_missing_ids_are_404(client):
    r = client.patch("/api/subjects/9999", json={"name": "x"})
    assert r.json()["error"]["code"] == "not_found"
    assert client.delete("/api/subjects/9999").status_code == 404


def test_other_users_subject_is_404(client, settings):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.models import Subject, User

    engine = create_engine(settings.database_url)
    with Session(engine) as db:
        other = User(email="other@example.test", is_local=False, monthly_budget_usd=0.25)
        db.add(other)
        db.flush()
        subj = Subject(user_id=other.id, name="Secret", name_key="secret")
        db.add(subj)
        db.commit()
        sid = subj.id
    assert client.get("/api/subjects").json() == []
    assert client.patch(f"/api/subjects/{sid}", json={"name": "Mine"}).status_code == 404
    assert client.delete(f"/api/subjects/{sid}").status_code == 404


def test_subjects_survive_restart(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(settings)) as c:
        c.post("/api/subjects", json={"name": "Networks"})
    with TestClient(create_app(settings)) as c:
        assert [x["name"] for x in c.get("/api/subjects").json()] == ["Networks"]


@pytest.mark.parametrize("payload", [{"name": 5}, {}])
def test_invalid_subject_body_reports_name_field(client, payload):
    r = client.post("/api/subjects", json=payload)
    assert r.status_code == 422
    assert "name" in r.json()["error"]["fields"]


def test_get_subject(client):
    s = client.post("/api/subjects", json={"name": "Physics"}).json()
    r = client.get(f"/api/subjects/{s['id']}")
    assert r.status_code == 200 and r.json()["name"] == "Physics"
    assert client.get("/api/subjects/9999").status_code == 404


def test_delete_subject_removes_lecture_files(client, settings, tmp_path):
    import io

    from tests.lecture_seed import four_page_pdf

    data = four_page_pdf(tmp_path / "s.pdf").read_bytes()
    s = client.post("/api/subjects", json={"name": "Physics"}).json()
    r = client.post(
        f"/api/subjects/{s['id']}/lectures",
        files={"file": ("a.pdf", io.BytesIO(data), "application/pdf")},
    )
    assert r.status_code == 201
    folders = [p.parent for p in settings.uploads_dir.glob("*/*/source.pdf")]
    assert len(folders) == 1
    assert client.delete(f"/api/subjects/{s['id']}").status_code == 204
    assert not folders[0].exists()
    assert client.get(f"/api/lectures/{r.json()['id']}").status_code == 404
