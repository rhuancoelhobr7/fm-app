"""Conta via account_state.json (serviço MQL5 AccountExport, Linux/Wine)."""
import json
import os
import time

import pytest

from app import day, mt5_client
from app.config import settings

PAYLOAD = {
    "ts": 1, "ts_local": 1, "connected": True,
    "account": {"login": 111, "server": "Srv", "currency": "USD",
                "balance": 5000.0, "equity": 5040.0, "margin": 100.0,
                "margin_free": 4940.0, "profit": 40.0, "leverage": 500},
    "positions": [{"ticket": 1, "symbol": "EURUSD", "type": "buy", "volume": 0.1,
                   "price_open": 1.1, "price_current": 1.101, "sl": 0, "tp": 0,
                   "profit": 10.0, "time": 1}],
    "closed_today": [{"ticket": 2, "symbol": "USDJPY", "type": "sell", "volume": 0.1,
                      "profit": 30.0, "time": 2}],
}


@pytest.fixture()
def acct_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "mt5_files_dir", str(tmp_path))
    monkeypatch.setattr(mt5_client, "mt5", None)
    return tmp_path


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def test_arquivo_fresco_conectado(acct_dir):
    _write(acct_dir / "account_state.json", PAYLOAD)
    acc = mt5_client.read_account()
    assert acc["connected"] is True
    assert acc["account"]["equity"] == 5040.0
    assert acc["positions"][0]["symbol"] == "EURUSD"
    assert acc["closed_today"][0]["profit"] == 30.0


def test_arquivo_velho_desconectado(acct_dir):
    p = acct_dir / "account_state.json"
    _write(p, PAYLOAD)
    old = time.time() - settings.stale_account - 10
    os.utime(p, (old, old))
    assert mt5_client.read_account()["connected"] is False


def test_sem_arquivo_desconectado(acct_dir):
    acc = mt5_client.read_account()
    assert acc["connected"] is False
    assert acc["positions"] == []


def test_corrompido_desconectado(acct_dir):
    (acct_dir / "account_state.json").write_text('{"connected": tru', encoding="utf-8")
    assert mt5_client.read_account()["connected"] is False


def test_day_usa_closed_today_do_arquivo(acct_dir):
    _write(acct_dir / "account_state.json", PAYLOAD)
    out = day.read_day(mt5_client.read_account())
    assert out["closed_total"] == pytest.approx(30.0)
    # USDJPY sell => cesta JPY comprada... perna: (USD,sell)/(JPY,buy) — 1 par
    assert out["baskets_closed"][0]["pnl"] == pytest.approx(30.0)
    assert out["baskets_open"][0] == {"ccy": "EUR", "dir": "buy", "pnl": 10.0, "pairs": 1}
