"""Fase 2: agrupamento de cestas, equity intraday e /api/day."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import day
from app.config import settings
from app.main import app


def test_pair_currencies():
    assert day.pair_currencies("EURUSD") == ("EUR", "USD")
    assert day.pair_currencies("eurusd.m") == ("EUR", "USD")
    assert day.pair_currencies("US30") is None


def test_pair_currencies_ignora_nao_g8():
    # 6+ letras não basta: cripto/metal/índice não é par de cesta
    assert day.pair_currencies("BTCUSD") is None
    assert day.pair_currencies("XAUUSD") is None
    assert day.pair_currencies("USDBTC") is None
    assert day.pair_currencies("USDUSD") is None


def test_cesta_nao_engole_cripto():
    items = [
        {"symbol": "USDCHF", "type": "sell", "profit": 10.0},
        {"symbol": "USDCAD", "type": "sell", "profit": 5.0},
        {"symbol": "BTCUSD", "type": "buy", "profit": 900.0},
    ]
    out = day.group_baskets(items)
    assert [(b["ccy"], b["dir"], b["pairs"]) for b in out] == [("USD", "sell", 2)]
    assert out[0]["pnl"] == pytest.approx(15.0)   # o BTC não entra no P&L da cesta


def test_cesta_compra_da_base():
    items = [
        {"symbol": "EURUSD", "type": "buy", "profit": 29.0},
        {"symbol": "EURJPY", "type": "buy", "profit": 37.1},
        {"symbol": "EURGBP", "type": "buy", "profit": 21.4},
    ]
    (b,) = day.group_baskets(items)
    assert (b["ccy"], b["dir"], b["pairs"]) == ("EUR", "buy", 3)
    assert b["pnl"] == pytest.approx(87.5)


def test_cesta_acha_perna_comum_entre_base_e_quote():
    # short USD montado com USD ora base (USDCHF/USDCAD sell) ora quote (EURUSD buy)
    items = [
        {"symbol": "USDCHF", "type": "sell", "profit": 14.2},
        {"symbol": "USDCAD", "type": "sell", "profit": 8.7},
        {"symbol": "EURUSD", "type": "buy", "profit": 11.9},
    ]
    (b,) = day.group_baskets(items)
    assert (b["ccy"], b["dir"], b["pairs"]) == ("USD", "sell", 3)
    assert b["pnl"] == pytest.approx(34.8)


def test_cestas_multiplas_e_avulso():
    items = [
        {"symbol": "USDCHF", "type": "sell", "profit": 14.2},
        {"symbol": "USDCAD", "type": "sell", "profit": 8.7},
        {"symbol": "EURUSD", "type": "buy", "profit": 11.9},
        {"symbol": "GBPJPY", "type": "buy", "profit": -7.6},
    ]
    out = day.group_baskets(items)
    assert [(b["ccy"], b["dir"]) for b in out] == [("USD", "sell"), ("GBP", "buy")]


def test_equity_sample_intervalo_e_virada_do_dia(tmp_path, monkeypatch):
    monkeypatch.setattr(day, "_EQ_DIR", tmp_path)
    monkeypatch.setattr(day, "_eq", {})   # estado por conta zerado
    acc = "conta1"
    pts = lambda: day._eq[acc]["points"]

    t1 = dt.datetime(2026, 7, 22, 10, 0).timestamp()
    day.equity_sample(10000.0, acc, now=t1)
    day.equity_sample(10010.0, acc, now=t1 + 5)   # dentro do intervalo: descartado
    day.equity_sample(10010.0, acc, now=t1 + 40)
    assert len(pts()) == 2

    t2 = dt.datetime(2026, 7, 23, 0, 1).timestamp()
    day.equity_sample(10020.0, acc, now=t2)       # virou o dia: curva zera
    assert pts() == [[round(t2, 1), 10020.0]]


def test_equity_sample_por_conta_isolado(tmp_path, monkeypatch):
    monkeypatch.setattr(day, "_EQ_DIR", tmp_path)
    monkeypatch.setattr(day, "_eq", {})
    t = dt.datetime(2026, 7, 22, 10, 0).timestamp()
    day.equity_sample(100.0, "a", now=t)
    day.equity_sample(200.0, "b", now=t)
    assert day._eq["a"]["points"] == [[round(t, 1), 100.0]]
    assert day._eq["b"]["points"] == [[round(t, 1), 200.0]]
    assert (tmp_path / "equity_day_a.json").exists()


def test_api_day_mock(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    r = TestClient(app).get("/api/day", params={"token": "tok-teste"})
    assert r.status_code == 200
    j = r.json()
    assert j["closed_total"] == pytest.approx(27.2)
    assert j["baskets_open"][0]["ccy"] == "EUR"
    assert j["baskets_closed"][0] == {"ccy": "USD", "dir": "sell", "pnl": 34.8, "pairs": 3}
    assert len(j["equity_curve"]) >= 2


def test_dia_separa_custo_avulso_do_resultado(monkeypatch):
    """O total dos fechados continua batendo com as linhas da tela; o custo
    avulso vira linha própria, e o líquido é a soma dos dois.

    Antes o custo avulso simplesmente não existia — o exporter descartava o
    deal (sem símbolo, tipo != BUY/SELL) e o dia parecia melhor do que foi.
    """
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    j = TestClient(app).get("/api/day", params={"token": "tok-teste"}).json()
    assert j["closed_total"] == pytest.approx(27.2)
    # -4,20 do deal avulso + 3 x -0,30 da abertura das posições ainda abertas
    assert j["costs_total"] == pytest.approx(-5.1)
    assert j["net_total"] == pytest.approx(22.1)
    assert j["net_total"] == pytest.approx(j["closed_total"] + j["costs_total"])
    assert {c["kind"] for c in j["costs"]} == {"commission", "open"}


def test_conta_sem_custo_avulso_fica_com_lista_vazia(monkeypatch):
    """Corretora que lança a comissão dentro do próprio deal do trade: não há
    avulso, e a linha extra não deve aparecer na tela."""
    monkeypatch.setattr(settings, "mock", False)
    d = day.read_day({"positions": [], "closed_today": [], "costs_today": []}, "x")
    assert d["costs"] == [] and d["costs_total"] == 0.0
    assert d["net_total"] == d["closed_total"] == 0.0
