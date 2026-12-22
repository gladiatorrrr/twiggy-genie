"""Health check, CORS, configuration and rate limits."""

import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.core.rate_limit import auth_rate_limit, eval_rate_limit
from app.db import get_db, pool_options
from app.main import app


def test_health_ok(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_health_reports_database_failure(client):
    class BrokenSession:
        def execute(self, _):
            raise OperationalError("SELECT 1", {}, Exception("down"))

    app.dependency_overrides[get_db] = BrokenSession
    try:
        assert client.get("/health").status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_cors_allows_only_configured_origins(client):
    allowed = client.get("/health", headers={"Origin": "http://localhost:3000"})
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in other.headers


def test_pool_size_zero_means_no_pool():
    from sqlalchemy.pool import NullPool

    assert pool_options(0, 10) == {"poolclass": NullPool}
    small = pool_options(2, 3)
    assert (small["pool_size"], small["max_overflow"], small["pool_pre_ping"]) == (2, 3, True)
    defaults = Settings(_env_file=None, database_url="postgres://u:p@h/d", jwt_secret="x" * 32)
    assert (defaults.db_pool_size, defaults.db_max_overflow) == (5, 10)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgres://u:p@h/d", jwt_secret="x" * 32,
                 db_pool_size=-1)  # fmt: skip


def test_config_defaults_and_validation(monkeypatch):
    for name in ("ENFORCE_OPEN_HOURS", "ETA_ROAD_FACTOR", "ETA_SPEED_KMH",
                 "HIGH_VALUE_LIMIT", "CONFIRMATION_MINUTES", "MAX_QUANTITY_PER_DISH"):  # fmt: skip
        monkeypatch.delenv(name)
    config = Settings(_env_file=None, database_url="postgres://u:p@host/db", jwt_secret="x" * 32)
    assert config.enforce_open_hours is False
    assert (config.eta_road_factor, config.eta_speed_kmh) == (1.3, 25)
    assert (config.high_value_limit, config.confirmation_minutes) == (2000, 10)
    assert config.max_quantity_per_dish == 20
    assert config.database_url == "postgresql+psycopg://u:p@host/db"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgres://x", jwt_secret="too-short")
    for name in ("eta_road_factor", "eta_speed_kmh", "simulator_speed"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, database_url="x", jwt_secret="x" * 32, **{name: 0})


@pytest.fixture
def frozen_clock(monkeypatch):
    """Keep the limiter in one window, so a test cannot straddle two minutes."""
    monkeypatch.setattr("app.core.rate_limit.time.time", lambda: 1_000_000.0)


def test_auth_is_rate_limited_but_other_routes_are_not(client, signup, frozen_clock):
    headers = signup()
    login = {"email": "x@example.com"}  # invalid on purpose: fails fast, still counted
    statuses = [client.post("/api/auth/login", json=login).status_code for _ in range(60)]
    assert statuses == [422] * 59 + [429]
    assert all(client.get("/api/me", headers=headers).status_code == 200 for _ in range(130))


def test_no_commerce_route_is_rate_limited(client, eval_user, monkeypatch, frozen_clock):
    headers = eval_user()
    monkeypatch.setattr(auth_rate_limit, "limit", 0)  # any limited route would now refuse
    monkeypatch.setattr(eval_rate_limit, "limit", 0)
    assert client.post("/api/eval/token", json={}).status_code == 429
    limited = []
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        url = path.format(restaurant_id="R001", order_id=uuid.uuid4())
        for method in methods:
            if client.request(method, url, headers=headers).status_code == 429:
                limited.append(path)
    assert sorted(limited) == [
        "/api/auth/guest",
        "/api/auth/login",
        "/api/auth/signup",
        "/api/eval/token",
    ]


def test_eval_token_allows_120_per_minute(client, frozen_clock):
    statuses = [client.post("/api/eval/token", json={}).status_code for _ in range(121)]
    assert statuses == [422] * 120 + [429]
