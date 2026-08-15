"""Conta dividida: indicadores de um terminal, conta+ordens de outro."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from app import config, exec_bridge
from app.config import Account, settings
from app.main import app


def _terminal(base, nome, *, login=None, css_ts=None):
    """Cria a pasta app_state de um terminal, com o que ele exportaria."""
    d = base / nome / "MQL5" / "Files" / "app_state"
    d.mkdir(parents=True)
    if login is not None:
        d.joinpath("account_state.json").write_text(json.dumps({
            "connected": True, "ts": time.time(),
            "account": {"login": login, "server": "S", "equity": 1000.0, "balance": 1000.0},
            "positions": [], "closed_today": [],
        }), encoding="utf-8")
    if css_ts is not None:
        d.joinpath("css_state.json").write_text(json.dumps({
            "ts": css_ts, "box": 0.5, "scale_max": 3.0, "tfs": [],
        }), encoding="utf-8")
    return d


@pytest.fixture()
def dividida(tmp_path, monkeypatch):
    """Conta cujo data_dir e trade_dir são terminais diferentes."""
    dados = _terminal(tmp_path, "wine-dados", css_ts=1700000000)
    exe = _terminal(tmp_path, "wine-exec", login=777)
    acc = Account(id="c1", label="Conta 1", data_dir=str(dados), trade_dir=str(exe))
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "api_token", "tok")
    monkeypatch.setattr(settings, "exec_enabled", True)
    monkeypatch.setattr(config, "get_accounts", lambda: [acc])
    monkeypatch.setattr(config, "resolve_account", lambda i: acc if i in (None, "c1") else None)
    for mod in ("app.main", "app.exec_bridge"):
        import sys
        m = sys.modules[mod]
        if hasattr(m, "get_accounts"):
            monkeypatch.setattr(m, "get_accounts", lambda: [acc])
        if hasattr(m, "resolve_account"):
            monkeypatch.setattr(m, "resolve_account", lambda i: acc if i in (None, "c1") else None)
    return acc, dados, exe


# ---- o modelo ----

def test_papeis_caem_no_terminal_certo():
    a = Account(id="x", label="X", data_dir="/d", trade_dir="/t")
    assert (a.data, a.trade, a.split) == ("/d", "/t", True)


def test_terminal_unico_continua_valendo():
    """accounts.json antigo (só files_dir) faz os dois papéis."""
    a = Account(id="x", label="X", files_dir="/u")
    assert (a.data, a.trade) == ("/u", "/u") and a.split is False


def test_um_papel_declarado_o_outro_cai_no_files_dir():
    a = Account(id="x", label="X", files_dir="/u", trade_dir="/t")
    assert (a.data, a.trade, a.split) == ("/u", "/t", True)


# ---- ponta a ponta ----

def test_indicadores_vem_do_data_e_conta_do_trade(dividida):
    acc, dados, exe = dividida
    client = TestClient(app)
    st = client.get("/api/state", params={"token": "tok", "account": "c1"}).json()
    assert st["sources"]["css"]["data"]["ts"] == 1700000000       # terminal de DADOS
    a = client.get("/api/account", params={"token": "tok", "account": "c1"}).json()
    assert a["account"]["login"] == 777                            # terminal de EXECUÇÃO
    assert client.get("/api/accounts", params={"token": "tok"}).json()["accounts"][0]["split"] is True


def test_ordem_e_kill_vao_pro_terminal_de_execucao(dividida):
    acc, dados, exe = dividida
    assert exec_bridge._dir_for("c1")[0] == str(exe)
    exec_bridge.kill_set(True)
    try:
        assert (exe.parent / "app_cmd" / "kill.txt").exists()
        assert not (dados.parent / "app_cmd").exists()   # o terminal de dados não recebe nada
    finally:
        exec_bridge.kill_set(False)


def test_conta_sem_terminal_de_execucao_nao_opera(tmp_path, monkeypatch):
    acc = Account(id="so_dados", label="X", data_dir=str(tmp_path))
    monkeypatch.setattr(exec_bridge, "resolve_account", lambda _i: acc)
    files_dir, err = exec_bridge._dir_for("so_dados")
    assert files_dir is None and "execução" in err["error"]
