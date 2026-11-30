"""Phase 1 tests for health endpoints, configuration defaults, and CORS."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client() -> TestClient:
    settings = Settings(
        environment="test",
        cors_origins="http://localhost:3000",
        gcp_project_id="resolvedock-hackathon",
        gcp_region="asia-south1",
    )
    return TestClient(create_app(settings=settings))


def test_health_endpoint_returns_ok() -> None:
    client = _make_client()
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "ResolveDock API"
    assert body["environment"] == "test"
    assert body["gcp_project_id"] == "resolvedock-hackathon"
    assert body["gcp_region"] == "asia-south1"
    assert "timestamp_utc" in body
    assert "X-Request-ID" in response.headers


def test_api_v1_health_endpoint_returns_ok() -> None:
    client = _make_client()
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"


def test_cors_allows_configured_frontend_origin() -> None:
    client = _make_client()
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_settings_parses_multiple_cors_origins() -> None:
    settings = Settings(cors_origins="http://localhost:3000, https://resolvedock.example.com ")
    assert settings.cors_origin_list == [
        "http://localhost:3000",
        "https://resolvedock.example.com",
    ]
