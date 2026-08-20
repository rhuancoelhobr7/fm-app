"""Auth: /api/* exige token via ?token= ou header X-Token."""
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    return TestClient(app)


@pytest.mark.parametrize("rota", ["/api/state", "/api/account", "/api/day", "/api/history", "/api/ping"])
def test_sem_token_401(client, rota):
    assert client.get(rota).status_code == 401


@pytest.mark.parametrize("rota", ["/api/state", "/api/account", "/api/day", "/api/history", "/api/ping"])
def test_token_errado_401(client, rota):
    assert client.get(rota, params={"token": "errado"}).status_code == 401


def test_token_via_query(client):
    r = client.get("/api/state", params={"token": "tok-teste"})
    assert r.status_code == 200
    assert set(r.json()["sources"]) == {"css", "ifm", "atr"}


def test_token_via_header(client):
    r = client.get("/api/ping", headers={"X-Token": "tok-teste"})
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_ws_token_errado_fecha_com_4401(client):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/ws?token=errado"):
            pass
    assert exc.value.code == 4401


def test_estatico_livre(client):
    assert client.get("/").status_code == 200
