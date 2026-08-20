"""Fase 2 — dados do dia: fechados de hoje, P&L por cesta e equity intraday.

Continua SOMENTE LEITURA (regra 2 do CLAUDE.md): usa apenas
history_deals_get e o que read_account já traz. Nenhuma função de ordem.

Cesta = (moeda, direção). Cada posição tem duas pernas — comprar EURUSD é
estar comprado em EUR e vendido em USD. O agrupamento acha gulosamente a
perna comum ao maior número de posições (a cesta da fase 3 terá a mesma
perna nos 7 pares), fecha essa cesta e repete com o que sobrar.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .config import settings
from . import mt5_client

# ---------------- cestas ----------------


# As 8 moedas do projeto. Mesma lista (e mesmo papel) do CCY8_ATR/CUR no MQL:
# símbolo cujas duas pontas não sejam G8 não é par de cesta.
CCY8 = frozenset({"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"})


def pair_currencies(symbol: str) -> tuple[str, str] | None:
    """'EURUSD', 'EURUSD.m', 'eurusd_i' -> ('EUR', 'USD'); não-FX G8 -> None.

    O filtro G8 não é decoração: BTCUSD e XAUUSD têm 6 letras e passavam num
    split cego, virando cesta "BTC"/"XAU" no painel do dia (e contaminando a
    cesta USD pela outra ponta). Os exportadores MQL já descartam esses
    símbolos por CURRENCY_BASE/PROFIT — aqui é a mesma regra.
    """
    s = "".join(ch for ch in symbol if ch.isalpha()).upper()
    if len(s) < 6:
        return None
    base, quote = s[:3], s[3:6]
    if base not in CCY8 or quote not in CCY8 or base == quote:
        return None
    return base, quote


def group_baskets(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Agrupa posições/fechamentos em cestas por (moeda, direção).

    items: dicts com symbol, type ('buy'/'sell' da posição original) e profit.
    """
    remaining = [it for it in items if pair_currencies(it["symbol"])]
    baskets: list[dict[str, Any]] = []
    while remaining:
        legs: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for it in remaining:
            base, quote = pair_currencies(it["symbol"])
            other = "sell" if it["type"] == "buy" else "buy"
            legs.setdefault((base, it["type"]), []).append(it)
            legs.setdefault((quote, other), []).append(it)
        (ccy, side), members = sorted(legs.items(), key=lambda kv: (-len(kv[1]), kv[0]))[0]
        baskets.append({
            "ccy": ccy,
            "dir": side,
            "pnl": round(sum(m["profit"] for m in members), 2),
            "pairs": len(members),
        })
        taken = {id(m) for m in members}
        remaining = [it for it in remaining if id(it) not in taken]
    baskets.sort(key=lambda b: -b["pnl"])
    return baskets


# ---------------- equity intraday ----------------

_EQ_INTERVAL_S = 30.0
_EQ_DIR = Path(__file__).resolve().parent.parent / "data"
# estado da curva POR CONTA: id -> {"loaded", "day", "points"}
_eq: dict[str, dict[str, Any]] = {}


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _eq_file(account_id: str) -> Path:
    return _EQ_DIR / f"equity_day_{account_id}.json"


def _eq_load_once(account_id: str) -> dict[str, Any]:
    """Recupera a curva do dia (da conta) se o backend reiniciou no meio do pregão."""
    st = _eq.setdefault(account_id, {"loaded": False, "day": "", "points": []})
    if st["loaded"]:
        return st
    st["loaded"] = True
    try:
        saved = json.loads(_eq_file(account_id).read_text(encoding="utf-8"))
        if saved.get("day") == _today():
            st["day"] = saved["day"]
            st["points"] = list(saved["points"])
    except (OSError, json.JSONDecodeError, KeyError):
        pass
    return st


def equity_sample(equity: float | None, account_id: str = "main", now: float | None = None) -> None:
    # em mock a curva é sintética (_mock_curve); amostrar aqui poluiria o
    # arquivo persistido e vazaria equity fake pro modo real no mesmo dia
    if equity is None or settings.mock:
        return
    st = _eq_load_once(account_id)
    now = time.time() if now is None else now
    day = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    if day != st["day"]:
        st["day"], st["points"] = day, []
    if st["points"] and now - st["points"][-1][0] < _EQ_INTERVAL_S:
        return
    st["points"].append([round(now, 1), round(float(equity), 2)])
    try:
        _EQ_DIR.mkdir(exist_ok=True)
        _eq_file(account_id).write_text(json.dumps({"day": st["day"], "points": st["points"]}), encoding="utf-8")
    except OSError:
        pass


def _mock_curve(account_id: str | None = None) -> list[list[float]]:
    """Curva sintética determinística até agora, terminando no equity mock."""
    now = time.time()
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    t0 = max(midnight, now - 6 * 3600)
    if now - t0 < 60:
        t0 = max(midnight - 1, now - 3600)
    balance, equity = (25000.0, 24880.0) if account_id == "demo2" else (10000.0, 10087.5)
    pts: list[list[float]] = []
    n = 72
    for i in range(n + 1):
        f = i / n
        wob = math.sin(f * 9.4) * 28 + math.sin(f * 23.1) * 9
        pts.append([
            round(t0 + (now - t0) * f, 1),
            round(balance + (equity - balance) * f + wob * (1 - 0.4 * f), 2),
        ])
    pts[-1][1] = equity
    return pts


# ---------------- fechados de hoje ----------------

_CLOSED_TTL_S = 10.0
_closed_cache: tuple[float, list[dict[str, Any]]] = (0.0, [])


def _mock_closed(account_id: str | None = None) -> list[dict[str, Any]]:
    base = int(datetime.now().replace(hour=9, minute=12, second=0, microsecond=0).timestamp())
    if account_id == "demo2":
        return [
            {"ticket": 951, "symbol": "GBPUSD", "type": "sell", "volume": 0.20,
             "profit": -60.0, "time": base + 1200},
        ]
    return [
        {"ticket": 901, "symbol": "USDCHF", "type": "sell", "volume": 0.10,
         "profit": 14.2, "time": base},
        {"ticket": 902, "symbol": "USDCAD", "type": "sell", "volume": 0.10,
         "profit": 8.7, "time": base + 240},
        {"ticket": 903, "symbol": "EURUSD", "type": "buy", "volume": 0.10,
         "profit": 11.9, "time": base + 460},
        {"ticket": 904, "symbol": "GBPJPY", "type": "buy", "volume": 0.05,
         "profit": -7.6, "time": base + 7200},
    ]


def _mock_costs(account_id: str | None = None) -> list[dict[str, Any]]:
    if account_id == "demo2":
        return []
    base = int(datetime.now().replace(hour=6, minute=0, second=0, microsecond=0).timestamp())
    tarde = int(datetime.now().replace(hour=17, minute=0, second=0, microsecond=0).timestamp())
    return [
        # comissão de abertura das 3 posições que continuam abertas
        {"ticket": 1029, "kind": "open", "symbol": "EURUSD", "amount": -0.30, "time": base},
        {"ticket": 1030, "kind": "open", "symbol": "EURJPY", "amount": -0.30, "time": base + 100},
        {"ticket": 1031, "kind": "open", "symbol": "EURGBP", "amount": -0.30, "time": base + 200},
        # comissão que a corretora lançou como deal próprio
        {"ticket": 1028, "kind": "commission", "symbol": "", "amount": -4.20, "time": tarde},
    ]


def _costs_today(account: dict[str, Any], account_id: str = "main") -> list[dict[str, Any]]:
    """Custo de hoje que o `closed_today` não conta. Dois casos:

    1. comissão/swap/taxa lançada pela corretora como deal PRÓPRIO, sem
       símbolo nem posição;
    2. a comissão de ABERTURA de posição que ainda está aberta (`kind="open"`)
       — ela sai do saldo na hora de abrir, e o `closed_today` só olha deal de
       saída.

    Nenhum dos dois é trade (por isso lista separada, e não linha falsa entre
    os fechados), mas os dois saíram do saldo. Sem eles o dia parece melhor do
    que foi — o erro que a §4 do ECOSSISTEMA.md existe para matar.

    Só chega aqui via serviço AccountExport; pela lib MetaTrader5 (Windows) o
    caminho ainda é o antigo e a lista vem vazia.
    """
    if settings.mock:
        return _mock_costs(account_id)
    return account.get("costs_today") or []


def _closed_today(account: dict[str, Any], account_id: str = "main") -> list[dict[str, Any]]:
    if settings.mock:
        return _mock_closed(account_id)
    # serviço AccountExport (Linux/Wine) já manda os fechados prontos
    ct = account.get("closed_today")
    if ct is not None:
        return ct
    global _closed_cache
    ts, cached = _closed_cache
    if time.time() - ts < _CLOSED_TTL_S:
        return cached
    mt5 = mt5_client.mt5
    if mt5 is None or not mt5_client._ensure_init():
        return cached
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    deals = mt5.history_deals_get(start, datetime.now() + timedelta(minutes=5)) or []
    closing = {mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_INOUT, mt5.DEAL_ENTRY_OUT_BY}
    out: list[dict[str, Any]] = []
    for d in deals:
        if not d.symbol or d.entry not in closing:
            continue
        out.append({
            "ticket": d.ticket,
            "symbol": d.symbol,
            # o deal de saída tem o sentido oposto ao da posição original
            "type": "buy" if d.type == mt5.DEAL_TYPE_SELL else "sell",
            "volume": d.volume,
            "profit": round(d.profit + d.commission + d.swap, 2),
            "time": d.time,
        })
    out.sort(key=lambda d: d["time"])
    _closed_cache = (time.time(), out)
    return out


# ---------------- payload ----------------


def read_day(account: dict[str, Any], account_id: str = "main") -> dict[str, Any]:
    """Monta o bloco `day` a partir da conta já lida (evita 2ª ida ao MT5)."""
    closed = _closed_today(account, account_id)
    costs = _costs_today(account, account_id)
    positions = account.get("positions") or []
    st = _eq_load_once(account_id)
    closed_total = round(sum(d["profit"] for d in closed), 2)
    costs_total = round(sum(c["amount"] for c in costs), 2)
    return {
        "date": _today(),
        "closed": closed,
        # total dos TRADES: continua batendo com as linhas que aparecem na tela
        "closed_total": closed_total,
        "costs": costs,
        "costs_total": costs_total,
        # o que a mesa conta: trades + custo avulso
        "net_total": round(closed_total + costs_total, 2),
        "baskets_open": group_baskets(positions),
        "baskets_closed": group_baskets(closed),
        "equity_curve": _mock_curve(account_id) if settings.mock else list(st["points"]),
    }
