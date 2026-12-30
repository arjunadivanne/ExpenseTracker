"""FastAPI contract, auth guard, password hashing, and JWT tests."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.security import create_access_token, decode_access_token, hash_password, verify_password

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "database_configured" in body
    assert "ai_fallback_enabled" in body


def test_password_hashing_and_jwt_roundtrip():
    pw_hash = hash_password("StrongPass123")
    assert verify_password("StrongPass123", pw_hash) is True
    assert verify_password("WrongPass", pw_hash) is False

    settings = Settings(database_url="postgresql://user:pass@localhost:5432/db")
    token = create_access_token("uid-1", "test@example.com", "Test User", settings)
    payload = decode_access_token(token, settings)
    assert payload["sub"] == "uid-1"
    assert payload["email"] == "test@example.com"


def test_protected_endpoints_require_bearer_token():
    for method, path in [
        ("GET", "/api/auth/me"),
        ("GET", "/api/statements"),
        ("GET", "/api/transactions"),
        ("GET", "/api/alerts"),
        ("GET", "/api/analytics/summary"),
        ("GET", "/api/forecast"),
        ("GET", "/api/households"),
        ("GET", "/api/categories"),
    ]:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"
