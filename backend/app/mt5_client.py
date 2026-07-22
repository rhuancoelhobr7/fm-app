"""Conta e posições via biblioteca oficial MetaTrader5 (só Windows).

Fase 1: SOMENTE LEITURA. Nenhuma função de ordem existe neste módulo —
execução entra na fase 3, atrás de dry-run + kill switch (ver CLAUDE.md).

Se a lib não estiver instalada (dev em outro SO) ou o terminal não abrir,
devolve {"connected": false} e o app mostra o painel de conta como offline.
"""
from __future__ import annotations

import time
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


def _mock_account() -> dict[str, Any]:
    return {
        "connected": True,
        "mock": True,
        "account": {
            "login": 12345678, "server": "Demo-Server", "currency": "USD",
            "balance": 10000.0, "equity": 10087.5, "margin": 214.3,
            "margin_free": 9873.2, "profit": 87.5, "leverage": 500,
        },
        "positions": [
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


def read_account() -> dict[str, Any]:
    if settings.mock:
        return _mock_account()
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
