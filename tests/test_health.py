from fastapi.testclient import TestClient

from ai_software_engineer.api.app import app


client = TestClient(app)


def test_health_reports_api_gateway_status() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "api-gateway"}
