"""Tests for FastAPI health-check and CORS configuration."""

from fastapi.testclient import TestClient


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["app"] == "MockSarthi"
    assert data["status"] == "running"
    assert data["health"] == "/health"


def test_health_endpoint_with_cors(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:8501"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:8501"

    data = response.json()
    assert data["app_name"] == "MockSarthi"
    assert "database" in data
    assert data["database"]["connected"] is True, (
        f"Database not connected: {data['database'].get('detail')}"
    )
    assert data["status"] == "ok"
