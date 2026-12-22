"""Tests run against a real Postgres database, separate from the development one."""

import os

# Set before anything imports app.config, which reads the environment once.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://twiggy:twiggy@localhost:5434/twiggy_test"
)
os.environ.update(
    DATABASE_URL=TEST_DATABASE_URL,
    DIRECT_DATABASE_URL=TEST_DATABASE_URL,
    JWT_SECRET="test-secret-that-is-at-least-32-characters",
    ACCESS_TOKEN_HOURS="24",
    EVAL_TOKEN_HOURS="168",
    AUTH_RATE_LIMIT_PER_MINUTE="60",
    EVAL_RATE_LIMIT_PER_MINUTE="120",
    ENFORCE_OPEN_HOURS="false",
    ALLOW_CROSS_CITY_ORDERS="false",
    SIMULATOR_SPEED="1",
    ETA_ROAD_FACTOR="1.3",
    ETA_SPEED_KMH="25",
    HIGH_VALUE_LIMIT="2000",
    CONFIRMATION_MINUTES="10",
    MAX_QUANTITY_PER_DISH="20",
    CORS_ORIGINS="http://localhost:3000",
)

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from anyio.from_thread import start_blocking_portal  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402

from app.core.rate_limit import auth_rate_limit, eval_rate_limit, guest_rate_limit  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dish  # noqa: E402
from scripts.seed import seed  # noqa: E402


@pytest.fixture(scope="session")
def database():
    """Create the test database from scratch using the real migration and seed."""
    url = make_url(TEST_DATABASE_URL)
    # This fixture drops the database, so refuse anything not clearly meant for tests.
    assert url.database and url.database.endswith("_test")
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    command.upgrade(Config("alembic.ini"), "head")
    with SessionLocal() as session:
        seed(session)
    yield
    engine.dispose()


@pytest.fixture(scope="session")
def portal(database):
    """Runs async clients from ordinary tests, with the app started once (MCP and Genie need its
    lifespan, which can only run once per process)."""
    with start_blocking_portal() as portal:
        with portal.wrap_async_context_manager(app.router.lifespan_context(app)):
            yield portal


@pytest.fixture
def db(database):
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client(database):
    """An API client with no users in the database and fresh rate limits."""
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE users CASCADE"))
    auth_rate_limit.counts.clear()
    eval_rate_limit.counts.clear()
    guest_rate_limit.counts.clear()
    return TestClient(app)


@pytest.fixture
def signup(client):
    """Create a user and return their auth header."""

    def create(email: str = "asha@example.com", **overrides) -> dict[str, str]:
        body = {
            "email": email,
            "password": "correct-horse",
            "name": "Asha",
            "diet": "veg",
            "city": "Pune",
        }
        response = client.post("/api/auth/signup", json=body | overrides)
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return create


@pytest.fixture
def eval_user(client):
    """Create an eval user, the way the graders do, and return their auth header."""

    def create(**overrides) -> dict[str, str]:
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 100_000}
        response = client.post("/api/eval/token", json=body | overrides)
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return create


@pytest.fixture
def find_dish(db):
    """The first dish (by id) that satisfies a condition."""

    def find(condition) -> Dish:
        return next(d for d in db.query(Dish).order_by(Dish.id) if condition(d))

    return find


@pytest.fixture
def add(client):
    """Call add_to_cart and return the raw response."""

    def call(headers: dict, dish_id: str, quantity: int = 1, **options):
        body = {"dish_id": dish_id, "quantity": quantity} | options
        return client.post("/api/cart/items", json=body, headers=headers)

    return call


@pytest.fixture
def edit_row(db):
    """Change a seeded restaurant or dish, and put it back after the test."""
    originals = []

    def edit(row, **values) -> None:
        for field, value in values.items():
            originals.append((row, field, getattr(row, field)))
            setattr(row, field, value)
        db.commit()

    yield edit
    for row, field, value in reversed(originals):
        setattr(row, field, value)
    db.commit()


@pytest.fixture
def freeze(monkeypatch):
    """Set the time that the services see."""

    def at(moment) -> None:
        monkeypatch.setattr("app.core.clock.now", lambda: moment)

    return at
