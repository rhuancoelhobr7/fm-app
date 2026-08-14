"""Troca de conta no terminal (relogin): gates, guarda de conta e o job."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from app import exec_bridge, mt5_switch
from app.config import Account, settings
from app.main import app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "tok")
    monkeypatch.setattr(settings, "mock", True)
    mt5_switch._jobs.clear()
    mt5_switch._mock_login.clear()
    return TestClient(app)


def _acc(tmp_path, **kw):
    base = dict(id="a", label="Conta A", files_dir=str(tmp_path), wine_prefix=str(tmp_path),
                login=111, server="Broker-Srv", password="s3nha")
    base.update(kw)
    return Account(**base)


def _write_state(tmp_path, login, positions=0, age_s=0.0):
    p = tmp_path / "account_state.json"
    p.write_text(json.dumps({
        "connected": True, "account": {"login": login, "server": "Broker-Srv"},
        "positions": [{"ticket": i} for i in range(positions)],
    }), encoding="utf-8")
    if age_s:
        old = time.time() - age_s
        import os
        os.utime(p, (old, old))
    return p


# ---- gates (why_not) ----

def test_sem_config_nao_troca(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    assert "wine_prefix" in mt5_switch.why_not(_acc(tmp_path, wine_prefix=""))
    assert "login/server" in mt5_switch.why_not(_acc(tmp_path, login=None))
    assert "senha" in mt5_switch.why_not(_acc(tmp_path, password="", password_env=""))


def test_switch_enabled_desliga(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "switch_enabled", False)
    assert "SWITCH_ENABLED" in mt5_switch.why_not(_acc(tmp_path))


def test_terminal_inexistente(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    # prefixo existe (tmp_path) mas não tem terminal64.exe dentro
    assert "terminal64.exe" in mt5_switch.why_not(_acc(tmp_path))


def test_contas_do_mesmo_prefixo_tem_o_mesmo_terminal_id(tmp_path):
    a, b = _acc(tmp_path, id="a"), _acc(tmp_path, id="b", login=222)
    assert mt5_switch.terminal_id(a) == mt5_switch.terminal_id(b) != ""
    assert mt5_switch.terminal_id(_acc(tmp_path, wine_prefix="")) == ""


# ---- quem está logado / guarda ----

def test_logged_state_le_o_arquivo(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    _write_state(tmp_path, 111, positions=2)
    st = mt5_switch.logged_state(_acc(tmp_path))
    assert st["login"] == 111 and st["positions"] == 2 and st["age_s"] < 5


def test_status_ready_so_com_arquivo_fresco(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    _write_state(tmp_path, 111)
    assert mt5_switch.status(_acc(tmp_path))["ready"] is True
    _write_state(tmp_path, 111, age_s=settings.stale_account + 60)   # terminal fechado
    assert mt5_switch.status(_acc(tmp_path))["ready"] is False
    _write_state(tmp_path, 999)                                     # outra conta
    st = mt5_switch.status(_acc(tmp_path))
    assert st["ready"] is False and st["logged"]["login"] == 999


def test_guarda_esconde_numeros_da_conta_vizinha(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    out = {"connected": True, "account": {"login": 999, "equity": 10.0}, "positions": [{"ticket": 1}]}
    g = mt5_switch.account_guard(_acc(tmp_path), out)
    assert g["connected"] is False and g["account"] is None and g["positions"] == []
    assert g["other_login"] == 999
    # login batendo => passa intacto; conta sem login configurado => não mexe
    assert mt5_switch.account_guard(_acc(tmp_path, login=999), out) == out
    assert mt5_switch.account_guard(_acc(tmp_path, login=None), out) == out


def test_execucao_bloqueada_na_conta_deslogada(tmp_path, monkeypatch):
    """Terminal compartilhado: sem isto a ordem sairia NA CONTA ERRADA."""
    monkeypatch.setattr(settings, "mock", False)
    _write_state(tmp_path, 999)
    acc = _acc(tmp_path)
    monkeypatch.setattr(exec_bridge, "resolve_account", lambda _id: acc)
    files_dir, err = exec_bridge._dir_for("a")
    assert files_dir is None and "logado na conta 999" in err["error"]
    _write_state(tmp_path, 111)
    assert exec_bridge._dir_for("a")[0] == str(tmp_path)


# ---- o .ini de login ----

def test_ini_tem_credenciais_e_permissao_restrita(tmp_path):
    (tmp_path / "drive_c").mkdir()
    path = mt5_switch._write_login_ini(_acc(tmp_path))
    txt = path.read_text(encoding="utf-8")
    assert "Login=111" in txt and "Password=s3nha" in txt and "Server=Broker-Srv" in txt
    assert (path.stat().st_mode & 0o777) == 0o600


def test_senha_vem_da_variavel_de_ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_PW_A", "do-ambiente")
    assert _acc(tmp_path, password_env="FM_PW_A", password="ignorada").secret() == "do-ambiente"


# ---- rotas ----

def test_rotas_pedem_token(client):
    assert client.get("/api/mt5/switch/status").status_code == 401
    assert client.post("/api/mt5/switch", json={"account": "demo"}).status_code == 401


def test_status_e_troca_em_mock(client):
    # demo3 divide o terminal com demo: começa deslogada
    st = client.get("/api/mt5/switch/status", params={"token": "tok", "account": "demo3"}).json()
    assert st["supported"] is True and st["ready"] is False and st["logged"]["login"] == 12345678
    # e o painel de conta dela não mostra os números da vizinha
    a = client.get("/api/account", params={"token": "tok", "account": "demo3"}).json()
    assert a["connected"] is False and a["other_login"] == 12345678

    r = client.post("/api/mt5/switch", json={"account": "demo3"}, params={"token": "tok"}).json()
    assert r["ok"] is True and r["job"]["state"] not in mt5_switch.DONE
    # segunda chamada no mesmo terminal é recusada enquanto roda
    r2 = client.post("/api/mt5/switch", json={"account": "demo3"}, params={"token": "tok"}).json()
    assert r2["ok"] is False and "andamento" in r2["error"]

    for _ in range(80):                       # o mock leva ~6s
        st = client.get("/api/mt5/switch/status", params={"token": "tok", "account": "demo3"}).json()
        if st["ready"]:
            break
        time.sleep(0.25)
    assert st["ready"] is True and st["job"]["state"] == "ok"
    a = client.get("/api/account", params={"token": "tok", "account": "demo3"}).json()
    assert a["connected"] is True and a["account"]["login"] == 33333333
    # e agora é a demo (mesmo terminal) que ficou de fora
    assert client.get("/api/mt5/switch/status",
                      params={"token": "tok", "account": "demo"}).json()["ready"] is False


def test_contas_em_terminais_diferentes_nao_pedem_troca(client):
    for acc_id in ("demo", "demo2"):
        st = client.get("/api/mt5/switch/status", params={"token": "tok", "account": acc_id}).json()
        assert st["ready"] is True
    ts = {a["id"]: a["terminal"] for a in
          client.get("/api/accounts", params={"token": "tok"}).json()["accounts"]}
    assert ts["demo"] == ts["demo3"] != ts["demo2"]
