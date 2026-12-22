import jwt
import pytest

from app.config import settings
from app.core.cities import CITY_CENTRES

BODY = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 300}


def profile(client, body: dict) -> dict:
    response = client.post("/api/eval/token", json=body)
    assert response.status_code == 200, response.text
    token = response.json()["token"]
    return client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()


def test_response_is_exactly_the_contract(client):
    response = client.post("/api/eval/token", json=BODY)
    assert response.status_code == 200
    assert set(response.json()) == {"token"}
    claims = jwt.decode(response.json()["token"], settings.jwt_secret, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 7 * 24 * 3600


def test_profile_is_saved_and_token_works(client):
    me = profile(client, BODY)
    assert (me["diet"], me["allergens"], me["city"]) == ("veg", ["peanut"], "Bengaluru")
    assert me["default_budget"] == 300
    assert me["is_eval_user"] is True
    assert (me["lat"], me["lng"]) == CITY_CENTRES["Bengaluru"]


def test_every_call_creates_a_fresh_user(client):
    assert profile(client, BODY)["id"] != profile(client, BODY)["id"]


def test_messy_but_valid_input(client):
    me = profile(client, {"diet": " VEG ", "allergens": ["Nuts", "KIWI"], "city": "bangalore"})
    assert me["city"] == "Bengaluru"
    assert me["allergens"] == ["peanut", "tree_nut"]
    assert me["other_allergens"] == ["kiwi"]
    assert me["default_budget"] == 500


@pytest.mark.parametrize(
    "change",
    [
        {"diet": "keto"},
        {"diet": 5},
        {"budget": 0},
        {"budget": -10},
        {"budget": "500"},
        {"budget": 10**12},
        {"allergens": "peanut"},
        {"allergens": [1]},
        {"city": "Kolkata"},
        {"city": None},
    ],
)
def test_malformed_input_is_rejected(client, change):
    assert client.post("/api/eval/token", json=BODY | change).status_code == 422


def test_broken_unicode_is_rejected_not_a_server_error(client):
    # Half of an emoji: valid JSON, but Postgres cannot store it.
    body = r'{"diet": "veg", "city": "Pune", "allergens": ["\ud800"]}'
    headers = {"Content-Type": "application/json"}
    response = client.post("/api/eval/token", content=body, headers=headers)
    assert response.status_code == 422
    assert "must be valid unicode" in response.text  # rejected for the right reason


def test_unknown_city_message_lists_valid_cities(client):
    response = client.post("/api/eval/token", json=BODY | {"city": "Kolkata"})
    assert "Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune" in response.text


def test_eval_users_cannot_log_in_with_a_password(client):
    email = profile(client, BODY)["email"]
    response = client.post("/api/auth/login", json={"email": email, "password": "no-such-user"})
    assert response.status_code == 401
