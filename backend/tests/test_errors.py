"""Every failure has the same shape: {"code", "message", "details"}."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.errors import ErrorCode
from app.main import app

SIGNUP = {
    "email": "asha@example.com", "password": "correct-horse", "name": "A",
    "diet": "veg", "city": "Pune",
}  # fmt: skip


def check(response, status: int, code: str) -> dict:
    body = response.json()
    assert set(body) == {"code", "message", "details"}
    assert (response.status_code, body["code"]) == (status, code)
    assert len(body["message"]) > 20
    return body


def test_auth_errors(client):
    response = client.get("/api/me")
    check(response, 401, "UNAUTHENTICATED")
    assert response.headers["www-authenticate"] == "Bearer"
    check(client.get("/api/me", headers={"Authorization": "Bearer x"}), 401, "UNAUTHENTICATED")
    login = {"email": "x@example.com", "password": "nope"}
    check(client.post("/api/auth/login", json=login), 401, "INVALID_CREDENTIALS")
    client.post("/api/auth/signup", json=SIGNUP)
    check(client.post("/api/auth/signup", json=SIGNUP), 409, "EMAIL_TAKEN")


def test_validation_errors_name_the_field(client):
    body = check(
        client.post("/api/auth/signup", json=SIGNUP | {"diet": "keto"}), 422, "VALIDATION_ERROR"
    )
    [field] = body["details"]["fields"]
    assert field["field"] == "body.diet"
    assert "veg" in field["problem"]
    check(client.post("/api/auth/signup", content="{"), 422, "VALIDATION_ERROR")


def test_framework_errors(client):
    check(client.get("/nothing-here"), 404, "ROUTE_NOT_FOUND")
    check(client.delete("/api/me"), 405, "METHOD_NOT_ALLOWED")


def test_rate_limit_error(client, monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.eval_rate_limit.limit", 0)
    response = client.post("/api/eval/token", json={})
    body = check(response, 429, "RATE_LIMITED")
    assert response.headers["retry-after"] == str(body["details"]["retry_after_seconds"])


def test_domain_errors(client, eval_user, add):
    check(client.post("/api/orders/preview", headers=eval_user()), 409, "CART_EMPTY")
    check(add(eval_user(), "D9999"), 404, "DISH_NOT_FOUND")


def test_bugs_do_not_leak_details(client, monkeypatch):
    def broken(*_):
        raise RuntimeError("secret database password")

    monkeypatch.setattr("app.api.eval.create_eval_user", broken)
    quiet = TestClient(app, raise_server_exceptions=False)
    response = quiet.post("/api/eval/token", json={"diet": "veg", "city": "Pune"})
    check(response, 500, "INTERNAL_ERROR")
    assert "secret" not in response.text


@pytest.mark.parametrize("code", list(ErrorCode))
def test_readme_lists_every_code(code):
    readme = Path(__file__).resolve().parents[2] / "README.md"
    assert f"| `{code}` |" in readme.read_text()
