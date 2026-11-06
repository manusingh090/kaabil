from fastapi.testclient import TestClient

from app.main import app
from app.routers import ROUTER_NAMES

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_all_routers_registered() -> None:
    tags = {tag for route in app.routes for tag in getattr(route, "tags", [])}
    assert "meta" in tags
    assert len(ROUTER_NAMES) == 19
