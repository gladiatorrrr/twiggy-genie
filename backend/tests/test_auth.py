import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import settings
from app.core.cities import CITY_CENTRES
from app.core.security import create_token


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_signup_then_login(client, signup):
    signup("Asha@Example.com")
    response = client.post(
        "/api/auth/login", json={"email": "ASHA@example.com", "password": "correct-horse"}
    )
    assert response.status_code == 200
    me = client.get("/api/me", headers=bearer(response.json()["access_token"])).json()
    assert me["email"] == "asha@example.com"
    assert me["is_eval_user"] is False
    assert "password_hash" not in me


def test_duplicate_email_is_rejected_in_any_case(client, signup):
    signup("asha@example.com")
    body = {"email": "ASHA@example.com", "password": "another-pass", "name": "B",
            "diet": "veg", "city": "Pune"}  # fmt: skip
    assert client.post("/api/auth/signup", json=body).status_code == 409


def test_wrong_password_and_unknown_email_look_the_same(client, signup):
    signup("asha@example.com")
    wrong = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "nope"})
    unknown = client.post("/api/auth/login", json={"email": "x@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_token_lifetime_comes_from_settings(signup):
    token = signup()["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    assert set(claims) == {"sub", "iat", "exp", "jti"}
    assert claims["exp"] - claims["iat"] == 24 * 3600


def bad_tokens() -> dict[str, str]:
    now = datetime.now(UTC)
    good = {"sub": str(uuid.uuid4()), "iat": now, "exp": now + timedelta(hours=1), "jti": "x"}
    secret = settings.jwt_secret
    return {
        "garbage": "not-a-token",
        "expired": create_token(uuid.uuid4(), timedelta(seconds=-1)),
        "wrong_secret": jwt.encode(good, "another-secret-that-is-32-characters!", "HS256"),
        "alg_none": jwt.encode(good, None, "none"),
        "no_expiry": jwt.encode({k: v for k, v in good.items() if k != "exp"}, secret, "HS256"),
        "sub_not_uuid": jwt.encode(good | {"sub": "admin"}, secret, "HS256"),
        "unknown_user": jwt.encode(good, secret, "HS256"),
    }


@pytest.mark.parametrize("name", bad_tokens())
def test_bad_tokens_are_rejected(client, name):
    response = client.get("/api/me", headers=bearer(bad_tokens()[name]))
    assert response.status_code == 401


def test_missing_token_is_rejected(client):
    assert client.get("/api/me").status_code == 401


def test_signup_without_address_gets_the_city_default(client, signup):
    me = client.get("/api/me", headers=signup(city=" bombay ")).json()
    assert me["city"] == "Mumbai"
    assert (me["lat"], me["lng"]) == CITY_CENTRES["Mumbai"]


def test_patch_changes_only_what_is_sent(client, signup):
    headers = signup(allergens=["milk", "kiwi"])
    body = {"diet": "JAIN", "default_budget": 300, "address_line": "12 MG Road",
            "lat": 18.52, "lng": 73.85}  # fmt: skip
    me = client.patch("/api/me", headers=headers, json=body).json()
    assert (me["diet"], me["default_budget"], me["address_line"]) == ("jain", 300, "12 MG Road")
    assert (me["allergens"], me["other_allergens"]) == (["dairy"], ["kiwi"])
    assert client.get("/api/me", headers=headers).json() == me


def test_patch_allergens_keeps_unknown_ones(client, signup):
    headers = signup(allergens=["egg"])
    me = client.patch("/api/me", headers=headers, json={"allergens": ["Seafood", "Sesame"]}).json()
    assert me["allergens"] == ["fish", "shellfish"]
    assert me["other_allergens"] == ["sesame"]


def test_changing_city_replaces_the_old_address(client, signup):
    headers = signup(address_line="12 MG Road", lat=18.52, lng=73.85)
    me = client.patch("/api/me", headers=headers, json={"city": "Delhi"}).json()
    assert me["address_line"] == "City centre, Delhi"
    assert (me["lat"], me["lng"]) == CITY_CENTRES["Delhi"]


@pytest.mark.parametrize(
    "body",
    [
        {"diet": "keto"},
        {"diet": None},
        {"default_budget": 0},
        {"default_budget": True},
        {"city": "Kolkata"},
        {"lat": 18.5},  # lng missing
        {"lat": 200, "lng": 73.8},
        {"name": "bad\x00name"},
        {"allergens": "milk"},
    ],
)
def test_invalid_profile_changes(client, signup, body):
    assert client.patch("/api/me", headers=signup(), json=body).status_code == 422


def test_users_cannot_see_or_change_each_other(client, signup):
    asha, ravi = signup("asha@example.com"), signup("ravi@example.com", name="Ravi")
    asha_before = client.get("/api/me", headers=asha).json()

    # Ravi tries to reach Asha's row by naming her id.
    response = client.patch(
        "/api/me", headers=ravi, json={"id": asha_before["id"], "name": "Hacked"}
    )
    assert response.json()["email"] == "ravi@example.com"
    assert client.get("/api/me", headers=asha).json() == asha_before


def test_validation_errors_do_not_echo_the_password(client):
    response = client.post("/api/auth/signup", json={"password": "my-secret-password"})
    assert response.status_code == 422
    assert "my-secret-password" not in response.text
