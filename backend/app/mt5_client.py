"""Conta e posições: lib oficial MetaTrader5 (Windows) OU account_state.json
escrito pelo serviço MQL5 AccountExport (Linux/Wine — caso desta máquina).

SOMENTE LEITURA. Nenhuma função de ordem existe neste módulo — execução
entra na fase 3, atrás de dry-run + kill switch (ver CLAUDE.md).

Ordem de resolução em modo real: lib instalada → lib; senão → arquivo;
senão → {"connected": false} e o app mostra o painel de conta offline.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .config import settings

try:
    import MetaTrader5 as mt5  # type: ignore
except ImportError:
    mt5 = None

_initialized = False
_last_try = 0.0
_RETRY_S = 15.0


def _ensure_init() -> bool:
    global _initialized, _last_try
    if mt5 is None:
        return False
    if _initialized:
        return True
    if time.time() - _last_try < _RETRY_S:
        return False
    _last_try = time.time()
    _initialized = bool(mt5.initialize())
    return _initialized


def _mock_account(account_id: str | None = None) -> dict[str, Any]:
    # contas fake distintas p/ testar o seletor sem terminais reais; a demo3
    # divide o "terminal" com a demo (exercita o relogin — ver mt5_switch)
    if account_id == "demo3":
        return {
            "connected": True, "mock": True,
            "account": {"login": 33333333, "server": "BrokerA-Demo", "currency": "USD",
                        "balance": 5000.0, "equity": 5031.0, "margin": 96.0,
                        "margin_free": 4935.0, "profit": 31.0, "leverage": 500},
            "positions": [],
        }
    b = account_id == "demo2"
    return {
        "connected": True,
        "mock": True,
        "account": {
            "login": 22222222 if b else 12345678,
            "server": "BrokerB-Demo" if b else "BrokerA-Demo",
            "currency": "USD",
            "balance": 25000.0 if b else 10000.0,
            "equity": 24880.0 if b else 10087.5,
            "margin": 512.0 if b else 214.3,
            "margin_free": 24368.0 if b else 9873.2,
            "profit": -120.0 if b else 87.5,
            "leverage": 100 if b else 500,
        },
        "positions": [] if b else [
            {"ticket": 1001, "symbol": "EURUSD", "type": "buy", "volume": 0.10,
             "price_open": 1.0842, "price_current": 1.0871, "sl": 1.0801,
             "tp": 1.0921, "profit": 29.0, "time": int(time.time()) - 7200},
            {"ticket": 1002, "symbol": "EURJPY", "type": "buy", "volume": 0.10,
             "price_open": 163.42, "price_current": 163.98, "sl": 162.80,
             "tp": 164.90, "profit": 37.1, "time": int(time.time()) - 7100},
            {"ticket": 1003, "symbol": "EURGBP", "type": "buy", "volume": 0.10,
             "price_open": 0.8419, "price_current": 0.8436, "sl": 0.8390,
             "tp": 0.8475, "profit": 21.4, "time": int(time.time()) - 7000},
        ],
    }


def _read_account_file(files_dir: str | None) -> dict[str, Any] | None:
    """account_state.json do serviço MQL5 AccountExport (mesma pasta app_state)."""
    files_dir = files_dir or settings.mt5_files_dir
    if not files_dir:
        return None
    path = Path(files_dir) / "account_state.json"
    try:
        age = time.time() - path.stat().st_mtime
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return None
    # serviço parado/terminal fechado => arquivo envelhece => offline
    connected = bool(data.get("connected")) and age <= settings.stale_account
    return {
        "connected": connected,
        "mock": False,
        "account": data.get("account"),
        "positions": data.get("positions") or [],
        "closed_today": data.get("closed_today"),
    }


def read_account(files_dir: str | None = None, account_id: str | None = None) -> dict[str, Any]:
    if settings.mock:
        return _mock_account(account_id)
    if mt5 is None:
        from_file = _read_account_file(files_dir)
        if from_file is not None:
            return from_file
        return {"connected": False, "mock": False, "account": None, "positions": []}
    if not _ensure_init():
        return {"connected": False, "mock": False, "account": None, "positions": []}
    if not _ensure_init():
        return {"connected": False, "mock": False, "account": None, "positions": []}

    info = mt5.account_info()
    if info is None:
        return {"connected": False, "mock": False, "account": None, "positions": []}

    positions = []
    for p in (mt5.positions_get() or []):
        positions.append({
            "ticket": p.ticket,
            "symbol": p.symbol,
            "type": "buy" if p.type == mt5.POSITION_TYPE_BUY else "sell",
            "volume": p.volume,
            "price_open": p.price_open,
            "price_current": p.price_current,
            "sl": p.sl,
            "tp": p.tp,
            "profit": p.profit,
            "time": p.time,
        })

    return {
        "connected": True,
        "mock": False,
        "account": {
            "login": info.login, "server": info.server, "currency": info.currency,
            "balance": info.balance, "equity": info.equity, "margin": info.margin,
            "margin_free": info.margin_free, "profit": info.profit,
            "leverage": info.leverage,
        },
        "positions": positions,
    }
