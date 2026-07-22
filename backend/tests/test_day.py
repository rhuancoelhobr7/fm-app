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
    monkeypatch.setattr(day, "_EQ_FILE", tmp_path / "eq.json")
    monkeypatch.setattr(day, "_eq_loaded", True)
    monkeypatch.setattr(day, "_eq_day", "")
    monkeypatch.setattr(day, "_eq_points", [])

    t1 = dt.datetime(2026, 7, 22, 10, 0).timestamp()
    day.equity_sample(10000.0, now=t1)
    day.equity_sample(10010.0, now=t1 + 5)   # dentro do intervalo: descartado
    day.equity_sample(10010.0, now=t1 + 40)
    assert len(day._eq_points) == 2

    t2 = dt.datetime(2026, 7, 23, 0, 1).timestamp()
    day.equity_sample(10020.0, now=t2)       # virou o dia: curva zera
    assert day._eq_points == [[round(t2, 1), 10020.0]]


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
