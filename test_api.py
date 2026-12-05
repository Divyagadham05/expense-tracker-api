import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
from database import get_db
from main import app, request_log, RATE_LIMIT

KEY = {"X-API-Key": "my-secret-key-123"}

# temporary database, used only for tests
engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                       poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_state():
    """Runs before every test: empty tables and a reset rate limiter."""
    models.Base.metadata.drop_all(bind=engine)
    models.Base.metadata.create_all(bind=engine)
    request_log.clear()
    yield


def add(title="Lunch", amount=120, category="food", date="2026-12-01"):
    return client.post("/api/v1/expenses", headers=KEY, json={
        "title": title, "amount": amount, "category": category, "date": date})


def test_missing_key_returns_401():
    assert client.get("/api/v1/expenses").status_code == 401


def test_wrong_key_returns_401():
    r = client.get("/api/v1/expenses", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_create_returns_201_and_location():
    r = add()
    assert r.status_code == 201
    assert r.headers["location"] == f"/api/v1/expenses/{r.json()['id']}"


def test_negative_amount_returns_422():
    assert add(amount=-5).status_code == 422


def test_get_unknown_id_returns_404():
    assert client.get("/api/v1/expenses/999", headers=KEY).status_code == 404


def test_filter_and_total_count_header():
    add("Lunch", 120, "food")
    add("Bus", 40, "travel")
    add("Dinner", 300, "food")
    r = client.get("/api/v1/expenses?category=food", headers=KEY)
    assert r.status_code == 200
    assert len(r.json()) == 2
    assert r.headers["x-total-count"] == "2"


def test_pagination():
    for i in range(3):
        add(f"Item {i}", 10 + i)
    r = client.get("/api/v1/expenses?limit=2&page=2", headers=KEY)
    assert len(r.json()) == 1
    assert r.headers["x-total-count"] == "3"


def test_limit_above_100_returns_422():
    assert client.get("/api/v1/expenses?limit=500", headers=KEY).status_code == 422


def test_put_replaces_and_patch_changes_one_field():
    exp_id = add().json()["id"]
    url = f"/api/v1/expenses/{exp_id}"

    r = client.patch(url, headers=KEY, json={"amount": 150})
    assert r.status_code == 200
    assert r.json()["amount"] == 150
    assert r.json()["title"] == "Lunch"          # unchanged

    r = client.put(url, headers=KEY, json={
        "title": "Dinner", "amount": 300, "category": "food", "date": "2026-12-06"})
    assert r.status_code == 200
    assert r.json()["title"] == "Dinner"


def test_put_with_missing_fields_returns_422():
    exp_id = add().json()["id"]
    r = client.put(f"/api/v1/expenses/{exp_id}", headers=KEY, json={"amount": 500})
    assert r.status_code == 422


def test_delete_returns_204_then_404():
    exp_id = add().json()["id"]
    url = f"/api/v1/expenses/{exp_id}"
    assert client.delete(url, headers=KEY).status_code == 204
    assert client.get(url, headers=KEY).status_code == 404


def test_summary_totals():
    add("Lunch", 120, "food")
    add("Dinner", 300, "food")
    add("Bus", 40, "travel")
    data = client.get("/api/v1/summary", headers=KEY).json()
    assert data["by_category"] == {"food": 420, "travel": 40}
    assert data["total"] == 460


def test_etag_returns_304_when_unchanged():
    exp_id = add().json()["id"]
    url = f"/api/v1/expenses/{exp_id}"
    first = client.get(url, headers=KEY)
    assert first.status_code == 200
    etag = first.headers["etag"]
    second = client.get(url, headers={**KEY, "If-None-Match": etag})
    assert second.status_code == 304


def test_rate_limit_returns_429():
    for _ in range(RATE_LIMIT):
        assert client.get("/", headers=KEY).status_code == 200
    assert client.get("/", headers=KEY).status_code == 429