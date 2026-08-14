"""Multi-conta: /api/accounts e seleção via ?account=."""
import pytest
from fastapi.testclient import TestClient

from app import config
from app.config import settings
from app.main import app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "tok")
    monkeypatch.setattr(settings, "mock", True)
    return TestClient(app)


def test_lista_contas_mock(client):
    r = client.get("/api/accounts", params={"token": "tok"})
    assert r.status_code == 200
    ids = [a["id"] for a in r.json()["accounts"]]
    assert ids == ["demo", "demo2", "demo3"]


def test_conta_default_e_selecionada(client):
    a = client.get("/api/account", params={"token": "tok"}).json()
    assert a["account"]["login"] == 12345678 and a["account_id"] == "demo"
    b = client.get("/api/account", params={"token": "tok", "account": "demo2"}).json()
    assert b["account"]["login"] == 22222222 and b["label"] == "Demo B"
    assert b["positions"] == []


def test_day_por_conta(client):
    a = client.get("/api/day", params={"token": "tok"}).json()
    b = client.get("/api/day", params={"token": "tok", "account": "demo2"}).json()
    assert a["closed_total"] == pytest.approx(27.2)
    assert b["closed_total"] == pytest.approx(-60.0)


def test_fallback_conta_unica(monkeypatch):
    # sem mock e sem accounts.json -> uma conta "main" do MT5_FILES_DIR
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "mt5_files_dir", "/tmp/x/app_state")
    accs = config.get_accounts()
    assert len(accs) == 1 and accs[0].id == "main"
    assert config.resolve_account(None).id == "main"
    assert config.resolve_account("nope") is None
