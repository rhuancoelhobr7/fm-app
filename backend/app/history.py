"""Fase B — histórico: deals crus do MT5 viram TRADES, com bruto, custo e líquido.

Lê `history_state.json` (escrito pelo serviço AccountExport) e devolve o que o
resto do app precisa. Continua SOMENTE LEITURA.

A regra que organiza este módulo: **o P&L bruto do MT5 não é o P&L da conta**.
A mesa olha a variação de saldo, e a variação de saldo já levou comissão, swap
e taxa. Então nada aqui devolve um número só — devolve `gross`, `cost` e `net`
separados, e quem decide regra usa o `net` (ver docs/ECOSSISTEMA.md §4).

Três baldes, e todo deal cai em exatamente um:

- `trades` — deals de compra/venda, pareados por `position_id`. Um trade tem
  as duas pontas, por isso o export manda o deal de entrada também: sem ele
  não há duração nem a comissão de abertura.
- `cash`   — depósito, saque, bônus. Mexem no saldo **sem ser resultado**, e
             nunca entram em regra de mesa.
- `loose`  — comissão, swap, taxa, correção e o que mais a corretora lançar
             como deal próprio, sem posição. Não é de trade nenhum, mas é
             dinheiro que saiu: entra no líquido do dia em que caiu.

O que não se conhece (`kind == "other"`) continua sendo somado no dinheiro —
é o que faz a conferência do §4.2 fechar mesmo num tipo de lançamento que não
foi previsto aqui.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .config import settings
from .day import pair_currencies

_FILE = "history_state.json"

# tipos de deal que são compra/venda de verdade
_TRADE_KINDS = frozenset({"buy", "sell"})
# tipos que mexem no saldo sem ser resultado de operação
_CASH_KINDS = frozenset({"balance", "credit", "bonus"})
# entradas que FECHAM (parcial ou totalmente) uma posição
_CLOSING = frozenset({"out", "inout", "out_by"})

# último bom por pasta, no mesmo espírito do state_reader: escrita parcial
# pega no meio não pode zerar o histórico na tela
_last_good: dict[str, dict[str, Any]] = {}
# cache do parse: o arquivo pode ter alguns MB e só muda quando um trade fecha
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def _mock_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "mock"


def _money(d: dict[str, Any]) -> float:
    """As quatro pontas de um deal, sempre juntas. Espelha DealMoney() no MQL."""
    return (float(d.get("profit") or 0.0) + float(d.get("commission") or 0.0)
            + float(d.get("swap") or 0.0) + float(d.get("fee") or 0.0))


def _pip_size(symbol: str) -> float | None:
    """Tamanho do pip do par. `None` quando não dá para afirmar.

    O export não carrega os digits do símbolo (e o símbolo pode nem existir
    mais no terminal), então a conversão só é feita onde a convenção é exata:
    os pares G8, que são o universo das cestas deste app. Ouro, cripto e
    índice ficam sem pips em vez de ganhar um número inventado.
    """
    ccy = pair_currencies(symbol)
    if not ccy:
        return None
    return 0.01 if ccy[1] == "JPY" else 0.0001


def _mock_shift(deals: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """Empurra o mock para o dia de hoje.

    O arquivo é estático (o `test_contract` precisa de uma forma fixa para
    conferir), mas um histórico ancorado em 2026 fica inútil para desenvolver:
    o Reports mostraria "últimos 30 dias" vazio. Então em MOCK o bloco inteiro
    é deslocado para o último deal cair hoje, preservando os intervalos.
    """
    times = [d.get("time") or 0 for d in deals]
    if not times:
        return deals
    hoje = time.localtime(now)
    alvo = time.mktime((hoje.tm_year, hoje.tm_mon, hoje.tm_mday,
                        18, 0, 0, 0, 0, -1))
    delta = int(alvo - max(times))
    return [{**d, "time": (d.get("time") or 0) + delta} for d in deals]


def _blank(now: float) -> dict[str, Any]:
    return {
        "ok": False, "ts": None, "age_s": None, "complete": False,
        "deals_total": 0, "trades": [], "cash": [], "loose": [],
        "totals": totals([], [], []), "read_ts": now,
    }


def totals(trades: list[dict], cash: list[dict], loose: list[dict]) -> dict[str, Any]:
    gross = sum(t["gross"] for t in trades)
    commission = sum(t["commission"] for t in trades)
    swap = sum(t["swap"] for t in trades)
    fee = sum(t["fee"] for t in trades)
    loose_sum = sum(x["amount"] for x in loose)
    return {
        "trades": len(trades),
        "gross": round(gross, 2),
        "commission": round(commission, 2),
        "swap": round(swap, 2),
        "fee": round(fee, 2),
        # SÓ o custo das pernas — o avulso tem campo próprio logo abaixo.
        # Identidade: net == gross + cost + loose, a mesma do reports.kpis() e
        # do reports.by_day(). Quando `cost` às vezes engolia o avulso, dois
        # blocos da mesma tela mostravam "custo" com sentidos diferentes.
        "cost": round(commission + swap + fee, 2),
        "loose": round(loose_sum, 2),
        "net": round(gross + commission + swap + fee + loose_sum, 2),
        # caixa fica FORA do líquido de propósito: saque não é prejuízo
        "cash": round(sum(c["amount"] for c in cash), 2),
    }


def build(deals: list[dict[str, Any]]) -> dict[str, Any]:
    """Deals crus -> {trades, cash, loose, money}. Puro: dá para testar sozinho."""
    positions: dict[int, list[dict[str, Any]]] = {}
    cash: list[dict[str, Any]] = []
    loose: list[dict[str, Any]] = []
    money = 0.0

    # 1ª passada: só os deals de trade, e a soma de TODO o dinheiro. A soma
    # não depende de eu saber classificar o deal — é ela que faz a conferência
    # do saldo fechar mesmo num tipo de lançamento que não foi previsto aqui.
    for d in deals:
        money += _money(d)
        if (d.get("kind") or "") in _TRADE_KINDS and int(d.get("position") or 0):
            positions.setdefault(int(d["position"]), []).append(d)

    # 2ª passada: o resto. Separada de propósito — a comissão de uma posição
    # pode vir ANTES dos deals dela no arquivo, e numa passada só ela cairia
    # em `loose` por acaso de ordenação.
    for d in deals:
        kind = d.get("kind") or ""
        pos = int(d.get("position") or 0)
        if kind in _TRADE_KINDS and pos:
            continue
        if kind in _CASH_KINDS:
            cash.append({"ticket": d.get("ticket"), "kind": kind,
                         "amount": round(_money(d), 2), "time": d.get("time")})
        elif pos and pos in positions:
            positions[pos].append(d)          # comissão/swap daquele trade
        elif _money(d):
            loose.append({"ticket": d.get("ticket"), "kind": kind or "other",
                          "amount": round(_money(d), 2), "time": d.get("time")})

    # 3ª passada: um trade por posição
    trades: list[dict[str, Any]] = []
    for pos, ds in positions.items():
        ds.sort(key=lambda d: (d.get("time") or 0, d.get("ticket") or 0))
        opens = [d for d in ds if d.get("entry") == "in" and d.get("kind") in _TRADE_KINDS]
        closes = [d for d in ds if d.get("entry") in _CLOSING and d.get("kind") in _TRADE_KINDS]

        # direção da POSIÇÃO: é a do deal de abertura. Sem abertura no
        # recorte (histórico cortado), inverte a do fechamento — mesma
        # regra que o closed_today já usa.
        if opens:
            side = opens[0]["kind"]
        elif closes:
            side = "buy" if closes[0]["kind"] == "sell" else "sell"
        else:
            continue

        vol_legs = opens or closes
        volume = sum(float(d.get("volume") or 0.0) for d in vol_legs)

        def _vwap(legs: list[dict[str, Any]]) -> float | None:
            v = sum(float(x.get("volume") or 0.0) for x in legs)
            if not legs or v <= 0:
                return None
            return round(sum(float(x.get("price") or 0.0) * float(x.get("volume") or 0.0)
                             for x in legs) / v, 5)

        open_price, close_price = _vwap(opens), _vwap(closes)
        open_time = min((d.get("time") or 0) for d in opens) if opens else None
        close_time = max((d.get("time") or 0) for d in closes) if closes else None

        gross = round(sum(float(d.get("profit") or 0.0) for d in ds), 2)
        commission = round(sum(float(d.get("commission") or 0.0) for d in ds), 2)
        swap = round(sum(float(d.get("swap") or 0.0) for d in ds), 2)
        fee = round(sum(float(d.get("fee") or 0.0) for d in ds), 2)

        symbol = next((d.get("symbol") for d in ds if d.get("symbol")), "")
        pip = _pip_size(symbol)
        pips = None
        if pip and open_price and close_price:
            delta = close_price - open_price
            if side == "sell":
                delta = -delta
            pips = round(delta / pip, 1)

        trades.append({
            "position": pos,
            "symbol": symbol,
            "type": side,
            "volume": round(volume, 2),
            "open_time": open_time,
            "close_time": close_time,
            "duration_s": (close_time - open_time) if (open_time and close_time) else None,
            "open_price": open_price,
            "close_price": close_price,
            "gross": gross,
            "commission": commission,
            "swap": swap,
            "fee": fee,
            "cost": round(commission + swap + fee, 2),
            "net": round(gross + commission + swap + fee, 2),
            "pips": pips,
            "open": close_time is None,
        })

    trades.sort(key=lambda t: (t["close_time"] or t["open_time"] or 0))
    cash.sort(key=lambda c: c["time"] or 0)
    loose.sort(key=lambda x: x["time"] or 0)
    return {"trades": trades, "cash": cash, "loose": loose, "money": round(money, 2)}


def read_history(files_dir: str | None = None, account_id: str = "main") -> dict[str, Any]:
    """Porta ÚNICA dos trades. Nada fora daqui abre o history_state.json.

    Concentrar aqui não é estilo: é o que permite trocar a fonte depois (um
    ledger acumulado em backend/data/, por exemplo) sem tocar em rota, front
    ou contrato — hoje isso está fora de escopo por decisão (§3.3).
    """
    now = time.time()
    base = _mock_dir() if settings.mock else Path(files_dir or settings.mt5_files_dir)
    key = str(base)
    path = base / _FILE

    raw_doc: dict[str, Any] | None = None
    age: float | None = None
    try:
        mtime = path.stat().st_mtime
        age = 0.0 if settings.mock else max(0.0, now - mtime)
        hit = _cache.get(key)
        if hit and hit[0] == mtime:
            raw_doc = hit[1]
        else:
            raw_doc = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            _cache[key] = (mtime, raw_doc)
            _last_good[key] = raw_doc
    except (FileNotFoundError, OSError):
        raw_doc = _last_good.get(key)
    except json.JSONDecodeError:
        # escrita parcial pega no meio: o próximo ciclo resolve
        raw_doc = _last_good.get(key)

    if not isinstance(raw_doc, dict):
        return _blank(now)

    deals = raw_doc.get("deals")
    if not isinstance(deals, list):
        return _blank(now)
    if settings.mock:
        deals = _mock_shift(deals, now)

    built = build(deals)
    return {
        "ok": True,
        "ts": raw_doc.get("ts"),
        # `age_s` é informativo e NÃO vira `stale`: histórico não é dado ao
        # vivo, e o arquivo só é reescrito quando a história muda (dirty check
        # no serviço). Quem diz se o terminal está vivo é o account_state.
        "age_s": None if age is None else round(age, 1),
        "complete": bool(raw_doc.get("complete")),
        "deals_total": int(raw_doc.get("deals_total") or len(deals)),
        "trades": built["trades"],
        "cash": built["cash"],
        "loose": built["loose"],
        "money": built["money"],
        "totals": totals(built["trades"], built["cash"], built["loose"]),
        "read_ts": now,
    }


# ---------------- conferência ----------------

# tolerância da conferência. O MQL grava com 2 casas e valores de corretora já
# vêm com 2 casas, então o erro de arredondamento é ~zero; uma diferença real
# (uma cobrança que não estamos lendo) é de dólares, não de centavos.
_TOL = 0.05


def reconcile(hist: dict[str, Any], balance: float | None) -> dict[str, Any]:
    """A soma de TODO deal tem que dar o saldo da conta.

    Com o histórico completo o depósito inicial é um deal de `balance`, então
    a identidade não precisa de "saldo inicial": `Σ todos os deals == saldo`.

    Se não fecha, tem cobrança que não está sendo lida. A tela mostra os
    números assim mesmo, com a diferença em destaque — nunca esconde, e nunca
    finge que está certo (§4.2).
    """
    if not hist.get("ok") or balance is None:
        return {"ok": None, "reason": "sem dados", "expected": None,
                "actual": balance, "diff": None}
    if not hist.get("complete"):
        # recorte por dias ou pelo teto de deals: falta o começo da conta, e
        # acusar diferença aqui seria acusar uma que não existe
        return {"ok": None, "reason": "histórico incompleto", "expected": None,
                "actual": round(balance, 2), "diff": None}
    expected = float(hist.get("money") or 0.0)
    diff = round(balance - expected, 2)
    return {
        "ok": abs(diff) <= _TOL,
        "reason": "" if abs(diff) <= _TOL else "há lançamento que o app não está lendo",
        "expected": round(expected, 2),
        "actual": round(balance, 2),
        "diff": diff,
    }
