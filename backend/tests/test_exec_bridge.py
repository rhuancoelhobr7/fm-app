"""Fase 3: kill switch, gates de execução e protocolo de comando."""
import json

import pytest

from app import exec_bridge
from app.config import settings


@pytest.fixture()
def bridge(tmp_path, monkeypatch):
    monkeypatch.setattr(exec_bridge, "_KILL_FILE", tmp_path / "kill_switch.json")
    monkeypatch.setattr(settings, "mt5_files_dir", str(tmp_path / "Files" / "app_state"))
    monkeypatch.setattr(settings, "exec_enabled", True)
    return tmp_path


def test_kill_persistido_e_espelhado(bridge):
    assert exec_bridge.kill_get() is False
    exec_bridge.kill_set(True)
    assert exec_bridge.kill_get() is True
    assert (bridge / "Files" / "app_cmd" / "kill.txt").exists()
    exec_bridge.kill_set(False)
    assert not (bridge / "Files" / "app_cmd" / "kill.txt").exists()


def test_kill_bloqueia_tudo(bridge):
    exec_bridge.kill_set(True)
    assert exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1")["error"] == "kill switch ativo"
    assert exec_bridge.execute("main", "x", [], "NZD")["error"] == "kill switch ativo"
    assert exec_bridge.close_basket("main", "NZD")["error"] == "kill switch ativo"


def test_exec_desligada_bloqueia(bridge, monkeypatch):
    monkeypatch.setattr(settings, "exec_enabled", False)
    assert "desligada" in exec_bridge.execute("main", "x", [], "NZD")["error"]
    assert "desligada" in exec_bridge.close_basket("main", "NZD")["error"]


def test_exposicao_bloqueia_execute(bridge, monkeypatch):
    monkeypatch.setattr(settings, "max_open_pairs_per_ccy", 2)
    pos = [{"symbol": "NZDUSD"}, {"symbol": "AUDNZD"}, {"symbol": "NZDJPY"}]
    r = exec_bridge.execute("main", "x", pos, "NZD")
    assert r["ok"] is False and "exposição" in r["error"]


def test_exposicao_ignora_nao_g8(bridge, monkeypatch):
    # BTCUSD/XAUUSD não são pares de USD: não podem consumir a cota da moeda
    monkeypatch.setattr(settings, "max_open_pairs_per_ccy", 2)
    pos = [{"symbol": "BTCUSD"}, {"symbol": "XAUUSD"}, {"symbol": "EURUSD"}]
    assert exec_bridge.open_pairs_of_ccy(pos, "USD") == 1


def test_plan_recusa_perna_nao_g8(bridge, monkeypatch):
    """Checagem cruzada: plano do EA com cripto dentro não vira ordem."""
    def fake_wait(files_dir, rid, timeout=1.0):
        return {"id": rid, "ok": True, "stage": "plan",
                "plan": {"legs": [{"sym": "EURJPY"}, {"sym": "BTCJPY.nx"}]}}

    monkeypatch.setattr(exec_bridge, "_wait_result", fake_wait)
    r = exec_bridge.plan("main", "JPY", "sell", 2, 1, "D1")
    assert r["ok"] is False and "fora do universo G8" in r["error"]
    assert "BTCJPY.nx" in r["error"]


def test_plan_aceita_cesta_g8(bridge, monkeypatch):
    """E não estorva o caminho feliz."""
    def fake_wait(files_dir, rid, timeout=1.0):
        return {"id": rid, "ok": True, "stage": "plan",
                "plan": {"legs": [{"sym": "EURJPY"}, {"sym": "GBPJPY.m"}]}}

    monkeypatch.setattr(exec_bridge, "_wait_result", fake_wait)
    assert exec_bridge.plan("main", "JPY", "sell", 2, 1, "D1")["ok"] is True


def test_conta_desconhecida(bridge):
    r = exec_bridge.plan("nao_existe", "NZD", "sell", 2, 1, "D1")
    assert r["ok"] is False and "desconhecida" in r["error"]


def test_plan_escreve_request_e_le_result(bridge, monkeypatch):
    monkeypatch.setattr(exec_bridge, "_RESULT_TIMEOUT_S", 0.5)
    cmd = bridge / "Files" / "app_cmd"

    real_wait = exec_bridge._wait_result

    def fake_wait(files_dir, rid, timeout=0.5):
        req = (cmd / "order_request.txt").read_text()
        assert f"id={rid}" in req and "action=plan" in req and "ccy=NZD" in req
        assert "risk_pct=1.00" in req and "tf=D1" in req
        (cmd / "order_result.json").write_text(json.dumps({"id": rid, "ok": True, "stage": "plan"}))
        return real_wait(files_dir, rid, timeout=1.0)

    monkeypatch.setattr(exec_bridge, "_wait_result", fake_wait)
    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1")
    assert r["ok"] is True and r["stage"] == "plan"


def test_plan_clampa_risco(bridge, monkeypatch):
    monkeypatch.setattr(settings, "max_risk_pct", 2.0)
    captured = {}

    def fake_wait(files_dir, rid, timeout=1.0):
        captured["req"] = (bridge / "Files" / "app_cmd" / "order_request.txt").read_text()
        return {"id": rid, "ok": True, "stage": "plan"}

    monkeypatch.setattr(exec_bridge, "_wait_result", fake_wait)
    exec_bridge.plan("main", "EUR", "buy", 2, 9.9, "W1")
    assert "risk_pct=2.00" in captured["req"]


def test_valida_entradas(bridge):
    assert exec_bridge.plan("main", "XXX", "sell", 2, 1, "D1")["ok"] is False
    assert exec_bridge.plan("main", "EUR", "lado", 2, 1, "D1")["ok"] is False
    assert exec_bridge.plan("main", "EUR", "buy", 2, 1, "H4")["ok"] is False
    assert exec_bridge.close_basket("main", "XXX")["ok"] is False


@pytest.fixture()
def captura_req(bridge, monkeypatch):
    """Intercepta o request escrito pro EA (sem esperar resposta)."""
    got = {}

    def fake_wait(files_dir, rid, timeout=1.0):
        got["req"] = (bridge / "Files" / "app_cmd" / "order_request.txt").read_text()
        return {"id": rid, "ok": True, "stage": "plan"}

    monkeypatch.setattr(exec_bridge, "_wait_result", fake_wait)
    return got


def test_plan_sl_opcional(captura_req):
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1")
    assert "sl=1" in captura_req["req"]
    assert "tp=1" in captura_req["req"]
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", use_sl=False)
    assert "sl=0" in captura_req["req"]


def test_plan_tp_opcional(captura_req):
    # stop com take profit (padrão)
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1")
    assert "tp=1" in captura_req["req"]
    assert "sl=1" in captura_req["req"]
    # stop SEM take profit (ordens com stop loss mas sem alvo automático)
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", use_tp=False)
    assert "tp=0" in captura_req["req"]
    assert "sl=1" in captura_req["req"]


def test_plan_alvo_manual(captura_req):
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "W1", tp_mode="manual", tp_pips=45)
    req = captura_req["req"]
    assert "tp_mode=manual" in req and "tp_pips=45.0" in req
    assert "tf=D1" in req                      # sem orçamento, o TF é irrelevante


def test_plan_alvo_atr_nao_manda_pips(captura_req):
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "W1", tp_mode="atr", tp_pips=45)
    assert "tp_mode=atr" in captura_req["req"] and "tp_pips=" not in captura_req["req"]


def test_plan_pct_do_orcamento(captura_req):
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1")
    assert "tp_pct=100.0" in captura_req["req"]        # default: orçamento inteiro
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_pct=40)
    assert "tp_pct=40.0" in captura_req["req"]
    # agora aceita mais de 100% do orçamento (ex.: 150%, 200%)
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_pct=150)
    assert "tp_pct=150.0" in captura_req["req"]
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_pct=200)
    assert "tp_pct=200.0" in captura_req["req"]
    # alvo manual não usa a % (o número de pips já é absoluto)
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_mode="manual", tp_pips=30, tp_pct=40)
    assert "tp_pct=" not in captura_req["req"]


def test_plan_valida_pct(bridge):
    for pct in (0, 0.5, 501, "abc"):
        r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_pct=pct)
        assert r["ok"] is False and "1..500" in r["error"]


def test_plan_isolar_pares(captura_req):
    # isolar por lista de pares
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", pairs=["NZDUSD", "NZDJPY"])
    assert "pairs=NZDUSD,NZDJPY" in captura_req["req"]
    # isolar por string CSV
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", pairs="NZDUSD, AUDNZD")
    assert "pairs=NZDUSD,AUDNZD" in captura_req["req"]
    # isolar um único par
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", pairs=["NZDUSD"])
    assert "pairs=NZDUSD" in captura_req["req"]
    # sem isolar (default / None)
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1")
    assert "pairs=" not in captura_req["req"]


def test_plan_isolar_pares_valida(bridge):
    # par fora do universo G8
    r = exec_bridge.plan("main", "USD", "buy", 2, 1, "D1", pairs=["BTCUSD"])
    assert r["ok"] is False and "fora do universo G8" in r["error"]
    # par não pertence à moeda da cesta
    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", pairs=["EURUSD"])
    assert r["ok"] is False and "não pertence à cesta NZD" in r["error"]


def test_plan_lote_por_ganho(captura_req):
    # padrão: risco% (o EA nem recebe target_money)
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1")
    assert "size_mode=risk" in captura_req["req"] and "target_money=" not in captura_req["req"]
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", size_mode="money", target_money=300)
    req = captura_req["req"]
    assert "size_mode=money" in req and "target_money=300.00" in req
    assert "risk_pct=1.00" in req          # segue indo (o EA ignora no modo money)


def test_plan_valida_ganho(bridge):
    for v in (0, 0.5, 1_000_001, "abc"):
        r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", size_mode="money", target_money=v)
        assert r["ok"] is False and "1..1000000" in r["error"]
    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", size_mode="xpto")
    assert r["ok"] is False and "risk ou money" in r["error"]


def test_plan_valida_alvo_manual(bridge):
    for pips in (0, 0.5, 20001, "abc"):
        r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_mode="manual", tp_pips=pips)
        assert r["ok"] is False and "1..20000" in r["error"]
    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_mode="xpto")
    assert r["ok"] is False and "atr, open, manual ou rr" in r["error"]


def test_api_exec_plan_tp_and_pairs(bridge, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr(settings, "api_token", "tok-teste")

    captured = {}

    def fake_wait(files_dir, rid, timeout=1.0):
        captured["req"] = (bridge / "Files" / "app_cmd" / "order_request.txt").read_text()
        return {"id": rid, "ok": True, "stage": "plan",
                "plan": {"plan_id": rid, "use_sl": True, "use_tp": False, "legs": []}}

    monkeypatch.setattr(exec_bridge, "_wait_result", fake_wait)
    client = TestClient(app)
    res = client.post("/api/exec/plan", params={"token": "tok-teste"}, json={
        "account": "main", "ccy": "NZD", "dir": "sell", "rr": 2, "risk_pct": 1,
        "sl": True, "tp": False, "tp_pct": 150, "pairs": ["NZDUSD"]
    })
    assert res.status_code == 200
    req = captured["req"]
    assert "sl=1" in req
    assert "tp=0" in req
    assert "tp_pct=150.0" in req
    assert "pairs=NZDUSD" in req


def test_plan_modo_abertura(captura_req):
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_mode="open", open_offset=5)
    req = captura_req["req"]
    assert "tp_mode=open" in req
    assert "open_offset=5.0" in req
    assert "tp_pct=" not in req
    assert "tp_pips=" not in req

    # alias "opening"
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_mode="opening", open_offset=0)
    req = captura_req["req"]
    assert "tp_mode=open" in req
    assert "open_offset=0.0" in req


def test_plan_valida_abertura(bridge):
    for off in (-51, 201, "abc"):
        r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_mode="open", open_offset=off)
        assert r["ok"] is False and "-50..200" in r["error"]
    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "M15", tp_mode="open", open_offset=5)
    assert r["ok"] is False and "tf deve ser D1 ou W1" in r["error"]


def test_plan_sl_atr_rolante_e_tp_rr(captura_req):
    exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1",
                     tp_mode="rr", sl_mode="atr", sl_tf="H1", sl_period=14, sl_mult=1.5)
    req = captura_req["req"]
    assert "sl=1" in req
    assert "sl_mode=atr" in req
    assert "sl_tf=H1" in req
    assert "sl_period=14" in req
    assert "sl_mult=1.50" in req
    assert "tp_mode=rr" in req


def test_plan_valida_sl_atr_rolante(bridge):
    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", tp_mode="rr", sl_mode="rr")
    assert r["ok"] is False and "ATR rolante" in r["error"]

    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", sl_mode="atr", sl_tf="W1")
    assert r["ok"] is False and "sl_tf" in r["error"]

    r = exec_bridge.plan("main", "NZD", "sell", 2, 1, "D1", sl_mode="atr", sl_mult=0.1)
    assert r["ok"] is False and "fora do intervalo" in r["error"]
