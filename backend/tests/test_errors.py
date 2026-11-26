from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.errors import AppError
from app.main import create_app


class Item(BaseModel):
    name: str
    qty: int


def make_app(settings):
    app = create_app(settings)

    @app.get("/api/_teapot")
    def teapot():
        raise AppError(418, "teapot", "No coffee.")

    @app.post("/api/_item")
    def item(body: Item):
        return body

    @app.get("/api/_boom")
    def boom():
        raise RuntimeError("boom")

    return app


def test_app_error_uses_its_status_code_and_shape(settings):
    with TestClient(make_app(settings)) as c:
        r = c.get("/api/_teapot")
    assert r.status_code == 418
    assert r.json() == {"error": {"code": "teapot", "message": "No coffee."}}


def test_validation_error_lists_failing_fields(settings):
    with TestClient(make_app(settings)) as c:
        r = c.post("/api/_item", json={"name": "x", "qty": "many"})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert "qty" in err["fields"]


def test_unhandled_exception_is_generic_500(settings):
    with TestClient(make_app(settings), raise_server_exceptions=False) as c:
        r = c.get("/api/_boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "boom" not in r.text


def test_validation_field_keys_drop_location_and_nest(settings):
    class Inner(BaseModel):
        b: int

    class Outer(BaseModel):
        a: Inner

    app = make_app(settings)

    @app.post("/api/_nested")
    def nested(body: Outer):
        return body

    @app.post("/api/_list")
    def listed(body: list[int]):
        return body

    with TestClient(app) as c:
        nested_fields = c.post("/api/_nested", json={"a": {"b": "x"}}).json()["error"]["fields"]
        list_fields = c.post("/api/_list", json=[1, "x"]).json()["error"]["fields"]
    assert "a.b" in nested_fields
    assert "1" in list_fields
