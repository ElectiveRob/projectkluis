import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(config, "DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    from app import auth

    auth._failed.clear()
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def authed(client):
    r = client.post("/api/v1/auth/setup", json={"name": "Sanne", "email": "sanne@example.com", "password": "geheim123"})
    assert r.status_code == 201
    client.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return client
