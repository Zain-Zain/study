import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def web(settings, tmp_path):
    root = tmp_path / "static"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<html>app</html>")
    (root / "assets" / "x.js").write_text("console.log(1)")
    (root / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("nope")
    with TestClient(create_app(settings.model_copy(update={"static_dir": root}))) as c:
        yield c


def test_assets_and_files(web):
    assert web.get("/assets/x.js").text == "console.log(1)"
    assert web.get("/favicon.svg").text == "<svg/>"


def test_unknown_paths_fall_back_to_index(web):
    for path in ("/", "/library/whatever", "/assets-not"):
        r = web.get(path)
        assert r.status_code == 200 and r.text == "<html>app</html>"


def test_api_stays_json_and_no_traversal(web):
    r = web.get("/api/unknown")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert web.get("/api/health").status_code == 200
    assert web.get("/%2e%2e/secret.txt").text == "<html>app</html>"


def test_off_by_default(client):
    assert client.get("/library/x").status_code == 404
