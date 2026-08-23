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
    # duas contas fake distintas p/ testar o seletor sem 2 terminais reais
    b = account_id == "demo2"
    return {
        "connected": True,
        "mock": True,
        # servidor fictício em UTC+3 (o mais comum): assim o caminho de
        # conversão é exercitado em dev, e não só em produção
        "server_utc_offset": 3 * 3600,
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


# offsets de corretora são múltiplos de 30min na prática (UTC+2, UTC+3…)
_OFFSET_PASSO = 1800
# nenhum servidor MT5 mora fora disto (o mais extremo é UTC-7/UTC+3). Serve de
# seguro contra amostra absurda — ver o congelamento do `ts` abaixo.
_OFFSET_MAX = 9 * 3600


def _passo(v: float) -> int:
    return int(round(v / _OFFSET_PASSO)) * _OFFSET_PASSO


def server_utc_offset(data: dict[str, Any], mtime: float | None) -> int | None:
    """Quantos segundos o relógio do servidor MT5 está à frente do UTC.

    Sem isto o app fatia o dia no calendário do BROKER e não no da mesa. Com
    um servidor UTC+3, tudo que fecha entre 21h e 24h UTC cai no dia seguinte
    do broker — e um dia válido some da conta porque foi partido em dois.

    **`ts` (TimeCurrent) é a hora do ÚLTIMO TICK, não o relógio do servidor.**
    Com o mercado fechado ele CONGELA enquanto o resto do mundo anda, então
    toda conta feita em cima dele (`ts - ts_gmt`, `ts - mtime`) envelhece junto:
    num domingo de manhã o erro já passa de 30h. Por isso a ordem é:

    1. `ts_srv - ts_gmt` (TimeTradeServer x TimeGMT): os dois saem do relógio
       do PC, nenhum congela. É o único exato com o mercado fechado.
    2. `ts - ts_gmt` (exporter antes do ts_srv): exato com o mercado ABERTO.
    3. A idade do arquivo. O `account_state.json` é reescrito a cada 1s, então
       `ts` menos o mtime é o offset. Arredondado ao passo de 30min, o erro de
       escrita some.

    As opções 2 e 3 existem para o conserto valer sem recompilar o MQL; as duas
    passam pelo teto de `_OFFSET_MAX`, que barra o caso escancarado de relógio
    congelado. Fora da faixa devolve `None` (offset desconhecido) em vez de um
    número inventado — quem chama já trata `None` como 0.
    """
    srv, gmt = data.get("ts_srv"), data.get("ts_gmt")
    if srv and gmt:
        return _passo(srv - gmt)

    ts = data.get("ts")
    if not ts:
        return None
    if gmt:
        return _plausivel(_passo(ts - gmt))
    if mtime is None:
        return None
    return _plausivel(_passo(ts - mtime))


def _plausivel(off: int) -> int | None:
    """Offset estimado em cima do `ts`: só vale se couber num broker real."""
    return off if abs(off) <= _OFFSET_MAX else None


def _read_account_file(files_dir: str | None) -> dict[str, Any] | None:
    """account_state.json do serviço MQL5 AccountExport (mesma pasta app_state)."""
    files_dir = files_dir or settings.mt5_files_dir
    if not files_dir:
        return None
    path = Path(files_dir) / "account_state.json"
    try:
        mtime = path.stat().st_mtime
        age = time.time() - mtime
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
        # estava faltando: o conserto do custo avulso (fase B) chegava até aqui
        # e morria, porque a chave não era repassada. Em MOCK funcionava, no
        # caminho real o dia continuava otimista.
        "costs_today": data.get("costs_today"),
        "server_utc_offset": server_utc_offset(data, mtime),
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
        "server_utc_offset": None,
        "account": {
            "login": info.login, "server": info.server, "currency": info.currency,
            "balance": info.balance, "equity": info.equity, "margin": info.margin,
            "margin_free": info.margin_free, "profit": info.profit,
            "leverage": info.leverage,
        },
        "positions": positions,
    }
