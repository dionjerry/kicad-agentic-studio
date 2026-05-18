"""Basic health check and settings tests."""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch


@pytest.fixture
def client():
    with (
        patch("src.mcp.client.init_mcp_client", new_callable=AsyncMock),
        patch("src.mcp.client.shutdown_mcp_client", new_callable=AsyncMock),
    ):
        from src.main import app

        with TestClient(app) as c:
            yield c


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_get_settings_no_config(client):
    response = client.get("/settings/")
    assert response.status_code == 200
    data = response.json()
    assert "ai_provider" in data


def test_list_projects(client):
    response = client.get("/projects/")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
