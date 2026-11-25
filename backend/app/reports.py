"""Fase C — Reports: estatística do que já foi operado.

Responde "como eu opero", não "estou passando no desafio" — regra de mesa é a
página Metas (fase D). Continua SOMENTE LEITURA.

Duas decisões que valem para o arquivo inteiro:

1. **Tudo roda no líquido** (regra 6 do CLAUDE.md). Win rate, profit factor,
   melhor trade, drawdown: todos no `net`. Um trade de +$0,40 de bruto com
   $0,60 de comissão é um trade PERDEDOR, e contá-lo como ganho inflaria o win
   rate exatamente nas operações que menos valem a pena. O `gross` aparece ao
   lado, para dar para ver quanto o custo come.

2. **A conta é aqui, não no front.** iPhone não deve varrer milhares de trades
   em JS a cada troca de aba, e a mesma agregação vai alimentar o motor de
   Metas — se o cálculo morasse no front, viraria duas implementações que
   divergem no primeiro ajuste.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from .day import group_baskets

# faixas de duração do trade (segundos, rótulo). A última é aberta.
_DUR_BUCKETS = [
    (300, "< 5min"),
    (1800, "5–30min"),
    (7200, "30min–2h"),
    (28800, "2–8h"),
    (86400, "8–24h"),
    (math.inf, "> 1 dia"),
]


def _dt(ts: float, tz_offset: int) -> datetime:
    """Timestamp -> data/hora no fuso pedido.

    `tz_offset` já vem RESOLVIDO por quem chama: é o fuso desejado menos o
    offset do servidor MT5 (ver `mt5_client.server_utc_offset`). Fazer essa
    conta aqui dentro exigiria passar a conta junto em toda chamada; deixá-la
    com o chamador mantém estas funções puras e testáveis com um número só.

    O timestamp do deal NÃO é epoch UTC: é epoch no relógio do servidor. Tratar
    um como o outro fatia o dia no calendário do broker — que foi exatamente o
    bug que fazia um dia válido sumir da contagem.
    """
    return datetime.fromtimestamp(ts + tz_offset, tz=timezone.utc)


def day_key(ts: float, tz_offset: int) -> str:
    return _dt(ts, tz_offset).strftime("%Y-%m-%d")


def _t_ref(t: dict[str, Any]) -> float:
    """Quando o trade CONTA: no fechamento. Aberto ainda não tem resultado."""
    return t.get("close_time") or t.get("open_time") or 0


# ---------------- curva de saldo ----------------


def equity_curve(hist: dict[str, Any], balance: float | None) -> list[list[float]]:
    """Saldo ao longo do tempo, reconstruído dos próprios lançamentos.

    Cada evento entra na hora em que o dinheiro mexeu de verdade: trade
    fechado no fechamento, trade ainda aberto só com o custo de abertura (que
    já saiu do saldo), avulso e caixa na hora deles.

    A curva é acumulada e depois deslocada para terminar no saldo ATUAL. Com
    histórico completo o deslocamento é zero (é o que a conferência do
    `history.reconcile` garante); com histórico cortado, é o que ancora a
    curva na realidade em vez de começar do nada.
    """
    ev: list[tuple[float, float]] = []
    for t in hist.get("trades") or []:
        if t.get("close_time"):
            ev.append((t["close_time"], t["net"]))
        elif t.get("open_time") and t.get("cost"):
            ev.append((t["open_time"], t["cost"]))
    for x in (hist.get("loose") or []) + (hist.get("cash") or []):
        ev.append((x.get("time") or 0, x.get("amount") or 0.0))
    if not ev:
        return []

    ev.sort(key=lambda e: e[0])
    acc = 0.0
    pts: list[list[float]] = []
    for ts, v in ev:
        acc += v
        pts.append([float(ts), round(acc, 2)])
    if balance is not None and pts:
        shift = balance - pts[-1][1]
        if abs(shift) > 0.005:
            pts = [[ts, round(v + shift, 2)] for ts, v in pts]
    return pts


# ---------------- KPIs ----------------


def _max_drawdown(pts: list[list[float]]) -> dict[str, Any]:
    """Maior queda pico-a-vale da curva, em dinheiro e em % do pico."""
    if not pts:
        return {"money": 0.0, "pct": 0.0, "peak": None, "trough": None}
    peak = pts[0][1]
    peak_ts = pts[0][0]
    worst = {"money": 0.0, "pct": 0.0, "peak": None, "trough": None}
    for ts, v in pts:
        if v > peak:
            peak, peak_ts = v, ts
        queda = peak - v
        if queda > worst["money"]:
            worst = {"money": round(queda, 2),
                     "pct": round(queda / peak * 100, 2) if peak else 0.0,
                     "peak": peak_ts, "trough": ts}
    return worst


def _streaks(nets: list[float]) -> tuple[int, int]:
    """Maior sequência de ganhos e de perdas (zero não quebra nem conta)."""
    best_w = best_l = cur_w = cur_l = 0
    for n in nets:
        if n > 0:
            cur_w, cur_l = cur_w + 1, 0
        elif n < 0:
            cur_l, cur_w = cur_l + 1, 0
        best_w, best_l = max(best_w, cur_w), max(best_l, cur_l)
    return best_w, best_l


def kpis(trades: list[dict[str, Any]], loose: list[dict[str, Any]],
         curve: list[list[float]]) -> dict[str, Any]:
    """Os números do topo da página.

    Dois totais de propósito: `net` é só o dos trades (é sobre ele que win
    rate, profit factor e expectancy fazem sentido — custo avulso não tem
    "acerto"), e `net_total` soma o avulso. **O que a tela mostra grande é o
    `net_total`**, senão o cabeçalho não bateria com a soma da tabela de dias
    — e número que não fecha na tela é o mesmo defeito que o painel Dia tinha.
    """
    fechados = [t for t in trades if not t.get("open")]
    nets = [t["net"] for t in fechados]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n < 0]
    soma_g = sum(wins)
    soma_p = abs(sum(losses))
    decididos = len(wins) + len(losses)
    dur = [t["duration_s"] for t in fechados if t.get("duration_s")]
    dd = _max_drawdown(curve)
    net = round(sum(nets), 2)
    solto = round(sum(x.get("amount") or 0.0 for x in loose), 2)
    net_total = round(net + solto, 2)
    sw, sl = _streaks(nets)
    return {
        "trades": len(fechados),
        "abertos": sum(1 for t in trades if t.get("open")),
        "net": net,
        "loose": solto,
        "net_total": net_total,
        "gross": round(sum(t["gross"] for t in fechados), 2),
        # SÓ o custo das pernas. Somar o avulso aqui fazia `gross + cost` dar
        # `net_total` enquanto `net` era outro número — três campos com cara de
        # trio (bruto, custo, líquido) que não fechavam entre si. O avulso tem
        # campo próprio (`loose`), e a identidade agora é a mesma do resto do
        # backend: net_total = gross + cost + loose.
        "cost": round(sum(t["cost"] for t in fechados), 2),
        "wins": len(wins),
        "losses": len(losses),
        # zero a zero (raro, mas existe) não é vitória nem derrota: fica fora
        # do denominador em vez de virar meia-vitória
        "zeros": len(nets) - decididos,
        "win_rate": round(len(wins) / decididos * 100, 1) if decididos else None,
        # profit factor sem perda nenhuma é infinito, não um número grande:
        # None diz isso, e a tela mostra "—" em vez de mentir um 999
        "profit_factor": round(soma_g / soma_p, 2) if soma_p else None,
        "expectancy": round(net / len(fechados), 2) if fechados else None,
        "avg_win": round(soma_g / len(wins), 2) if wins else None,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else None,
        "best": round(max(nets), 2) if nets else None,
        "worst": round(min(nets), 2) if nets else None,
        "streak_win": sw,
        "streak_loss": sl,
        "max_dd": dd,
        # quanto de lucro para cada real de drawdown: mede se o ganho pagou o
        # susto. Sem drawdown não há razão a calcular.
        "recovery": round(net_total / dd["money"], 2) if dd["money"] else None,
        "dur_avg": round(sum(dur) / len(dur)) if dur else None,
        "dur_med": round(sorted(dur)[len(dur) // 2]) if dur else None,
    }


# ---------------- agregações ----------------


def by_day(trades: list[dict[str, Any]], loose: list[dict[str, Any]],
           tz_offset: int) -> list[dict[str, Any]]:
    """Um dia por linha, com o avulso do dia somado no líquido.

    Identidade da linha: `net == gross + cost + loose` — `cost` é o custo das
    PERNAS e `loose` é o lançamento sem símbolo. É a mesma identidade do
    `kpis()` e do `history.totals()`: um `cost` que às vezes engolia o avulso
    era o que fazia dois blocos da mesma tela discordarem.
    """
    dias: dict[str, dict[str, Any]] = {}

    def bucket(k: str) -> dict[str, Any]:
        return dias.setdefault(k, {"date": k, "trades": 0, "wins": 0, "losses": 0,
                                   "gross": 0.0, "cost": 0.0, "loose": 0.0,
                                   "net": 0.0, "best": None, "worst": None,
                                   "worst_t": None, "dur": [], "symbols": set(),
                                   "raw": [], "pair_agg": {}})

    for t in trades:
        if t.get("open"):
            continue
        d = bucket(day_key(_t_ref(t), tz_offset))
        d["trades"] += 1
        d["gross"] += t["gross"]
        d["cost"] += t["cost"]
        d["net"] += t["net"]
        if t["net"] > 0:
            d["wins"] += 1
        elif t["net"] < 0:
            d["losses"] += 1
        d["best"] = t["net"] if d["best"] is None else max(d["best"], t["net"])
        # o pior trade do dia leva junto QUEM ele é. Um número solto ("pior
        # trade -414,23") não dá para conferir, e o líquido de um trade nunca
        # é o que o MT5 mostra na coluna de lucro: comissão e swap já entraram.
        # Sem o par e a repartição bruto/custo, um número certo é
        # indistinguível de um bug — e a dúvida cai sobre a régua da mesa.
        if d["worst"] is None or t["net"] < d["worst"]:
            d["worst"] = t["net"]
            d["worst_t"] = {"symbol": t.get("symbol") or "",
                            "gross": t["gross"], "cost": t["cost"],
                            "net": round(t["net"], 2), "time": _t_ref(t)}
        if t.get("duration_s"):
            d["dur"].append(t["duration_s"])
        sym = t.get("symbol") or ""
        ttype = t.get("type") or ""
        if sym:
            d["symbols"].add(sym)
            if ttype in ("buy", "sell"):
                d["raw"].append({"symbol": sym, "type": ttype, "profit": t["net"]})
            pa = d["pair_agg"].setdefault(sym, {"symbol": sym, "n": 0, "net": 0.0, "buy": 0, "sell": 0})
            pa["n"] += 1
            pa["net"] += t["net"]
            if ttype in ("buy", "sell"):
                pa[ttype] += 1

    for x in loose:
        d = bucket(day_key(x.get("time") or 0, tz_offset))
        d["loose"] += x.get("amount") or 0.0
        d["net"] += x.get("amount") or 0.0
        # o avulso NÃO entra em `cost`: lá mora o custo das pernas. Ele já tem
        # campo próprio, e a linha do dia fecha por `gross + cost + loose`.

    saida = []
    acc = 0.0
    for k in sorted(dias):
        d = dias[k]
        acc += d["net"]
        dur = d.pop("dur")
        raw = d.pop("raw")
        pair_agg = d.pop("pair_agg")
        pairs_list = sorted(
            [{"symbol": s, "n": p["n"], "net": round(p["net"], 2),
              "buy": p["buy"], "sell": p["sell"]}
             for s, p in pair_agg.items()],
            key=lambda x: -abs(x["net"]),
        )
        saida.append({**d,
                      "gross": round(d["gross"], 2), "cost": round(d["cost"], 2),
                      "loose": round(d["loose"], 2), "net": round(d["net"], 2),
                      "best": None if d["best"] is None else round(d["best"], 2),
                      "worst": None if d["worst"] is None else round(d["worst"], 2),
                      "worst_t": d["worst_t"],
                      "cum": round(acc, 2),
                      "dur_avg": round(sum(dur) / len(dur)) if dur else None,
                      "symbols": len(d["symbols"]),
                      "baskets": group_baskets(raw),
                      "pairs": pairs_list,
                      # a chave já está no fuso pedido: basta ler o dia dela
                      "dow": datetime.strptime(k, "%Y-%m-%d").weekday()})
    return saida


_DOW_PT = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")


def week_summary(days_all: list[dict[str, Any]], hoje: str,
                 day_data: dict[str, Any] | None = None,
                 floating: float = 0.0,
                 min_day: float | None = None) -> dict[str, Any]:
    """Resumo da semana corrente (segunda a domingo) para o painel de Operações."""
    today_dt = datetime.strptime(hoje, "%Y-%m-%d")
    monday = today_dt - timedelta(days=today_dt.weekday())
    by_date = {d["date"]: d for d in (days_all or [])}

    if hoje not in by_date and day_data and (day_data.get("closed") or day_data.get("net_total")):
        closed = day_data.get("closed") or []
        by_date[hoje] = {
            "date": hoje,
            "net": float(day_data.get("net_total") or 0.0),
            "trades": len(closed),
            "wins": sum(1 for c in closed if (c.get("profit") or 0) > 0),
            "losses": sum(1 for c in closed if (c.get("profit") or 0) < 0),
            "baskets": list(day_data.get("baskets_closed") or []),
            "pairs": [],
        }

    week_rows: list[dict[str, Any]] = []
    basket_agg: dict[tuple[str, str], dict[str, Any]] = {}
    for offset in range(7):
        dt = monday + timedelta(days=offset)
        ds = dt.strftime("%Y-%m-%d")
        row = by_date.get(ds)
        if offset >= 5 and row is None:
            continue
        r = row or {}
        bks = list(r.get("baskets") or [])
        for b in bks:
            key = (b["ccy"], b["dir"])
            agg = basket_agg.setdefault(key, {"ccy": b["ccy"], "dir": b["dir"], "pnl": 0.0, "pairs": 0})
            agg["pnl"] += float(b.get("pnl") or 0.0)
            agg["pairs"] += int(b.get("pairs") or 0)
        week_rows.append({
            "date": ds,
            "dow": offset,
            "label": _DOW_PT[offset],
            "net": round(float(r.get("net") or 0.0), 2),
            "trades": int(r.get("trades") or 0),
            "wins": int(r.get("wins") or 0),
            "losses": int(r.get("losses") or 0),
            "baskets": bks,
            "is_today": ds == hoje,
        })

    baskets = sorted(
        [{**v, "pnl": round(v["pnl"], 2)} for v in basket_agg.values()],
        key=lambda b: -b["pnl"],
    )
    end_dt = monday + timedelta(days=max(4, week_rows[-1]["dow"] if week_rows else 4))
    traded = [r for r in week_rows if r["trades"] > 0 or r["net"] != 0]
    return {
        "start": monday.strftime("%Y-%m-%d"),
        "end": end_dt.strftime("%Y-%m-%d"),
        "label": f"{monday.strftime('%d/%m')} – {end_dt.strftime('%d/%m')}",
        "today": hoje,
        "net": round(sum(r["net"] for r in week_rows), 2),
        "floating": round(float(floating or 0.0), 2),
        "trades": sum(r["trades"] for r in week_rows),
        "wins": sum(r["wins"] for r in week_rows),
        "losses": sum(r["losses"] for r in week_rows),
        "valid_days": sum(1 for r in week_rows if min_day and r["net"] >= min_day),
        "best_day": round(max((r["net"] for r in traded), default=0.0), 2),
        "baskets": baskets,
        "days": week_rows,
    }


def by_basket(trades: list[dict[str, Any]], tz_offset: int) -> list[dict[str, Any]]:
    """Performance por (moeda, direção) — como este app opera de verdade.

    O agrupamento roda **por dia**, e não sobre o período inteiro, porque
    `group_baskets` acha a perna comum ao maior número de posições: jogado
    num mês inteiro ele fundiria trinta cestas de USD numa só e o "quantas
    cestas" perderia o sentido. Um dia é o ciclo natural da estratégia.
    """
    por_dia: dict[str, list[dict[str, Any]]] = {}
    for t in trades:
        if t.get("open"):
            continue
        por_dia.setdefault(day_key(_t_ref(t), tz_offset), []).append(
            {"symbol": t["symbol"], "type": t["type"], "profit": t["net"]})

    agg: dict[tuple[str, str], dict[str, Any]] = {}
    for dia, itens in por_dia.items():
        for b in group_baskets(itens):
            g = agg.setdefault((b["ccy"], b["dir"]),
                               {"ccy": b["ccy"], "dir": b["dir"], "n": 0,
                                "wins": 0, "net": 0.0, "pairs": 0})
            g["n"] += 1
            g["net"] += b["pnl"]
            g["pairs"] += b["pairs"]
            if b["pnl"] > 0:
                g["wins"] += 1

    saida = [{**g, "net": round(g["net"], 2),
              "avg": round(g["net"] / g["n"], 2) if g["n"] else 0.0,
              "pairs_avg": round(g["pairs"] / g["n"], 1) if g["n"] else 0.0,
              "win_rate": round(g["wins"] / g["n"] * 100, 1) if g["n"] else None}
             for g in agg.values()]
    saida.sort(key=lambda g: -g["net"])
    return saida


def by_symbol(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    agg: dict[str, dict[str, Any]] = {}
    for t in trades:
        if t.get("open"):
            continue
        g = agg.setdefault(t["symbol"] or "—",
                           {"symbol": t["symbol"] or "—", "n": 0, "wins": 0,
                            "gross": 0.0, "cost": 0.0, "net": 0.0, "pips": 0.0,
                            "sem_pips": False, "buy": 0, "sell": 0})
        g["n"] += 1
        g["gross"] += t["gross"]
        g["cost"] += t["cost"]
        g["net"] += t["net"]
        g[t["type"]] = g.get(t["type"], 0) + 1
        if t["net"] > 0:
            g["wins"] += 1
        if t.get("pips") is None:
            g["sem_pips"] = True
        else:
            g["pips"] += t["pips"]

    saida = [{**g, "gross": round(g["gross"], 2), "cost": round(g["cost"], 2),
              "net": round(g["net"], 2),
              # par sem convenção de pip (ouro/cripto) não ganha total inventado
              "pips": None if g["sem_pips"] else round(g["pips"], 1),
              "win_rate": round(g["wins"] / g["n"] * 100, 1) if g["n"] else None}
             for g in agg.values()]
    for g in saida:
        g.pop("sem_pips", None)
    saida.sort(key=lambda g: -g["net"])
    return saida


def by_side(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    agg: dict[str, dict[str, Any]] = {
        "buy": {"dir": "buy", "n": 0, "wins": 0, "net": 0.0},
        "sell": {"dir": "sell", "n": 0, "wins": 0, "net": 0.0},
    }
    for t in trades:
        if t.get("open") or t["type"] not in agg:
            continue
        g = agg[t["type"]]
        g["n"] += 1
        g["net"] += t["net"]
        if t["net"] > 0:
            g["wins"] += 1
    return [{**g, "net": round(g["net"], 2),
             "win_rate": round(g["wins"] / g["n"] * 100, 1) if g["n"] else None}
            for g in agg.values()]


def by_hour(trades: list[dict[str, Any]], tz_offset: int) -> dict[str, Any]:
    """Mapa dia-da-semana × hora: em que janela eu ganho dinheiro.

    A hora é a de ABERTURA — é quando eu decidi entrar, que é o que se quer
    julgar. A hora do fechamento costuma ser do alvo, não minha.
    """
    celulas: dict[tuple[int, int], dict[str, Any]] = {}
    horas: dict[int, dict[str, Any]] = {}
    for t in trades:
        if t.get("open") or not t.get("open_time"):
            continue
        d = _dt(t["open_time"], tz_offset)
        k = (d.weekday(), d.hour)
        c = celulas.setdefault(k, {"dow": k[0], "hour": k[1], "n": 0, "net": 0.0, "wins": 0})
        c["n"] += 1
        c["net"] += t["net"]
        if t["net"] > 0:
            c["wins"] += 1
        h = horas.setdefault(d.hour, {"hour": d.hour, "n": 0, "net": 0.0, "wins": 0})
        h["n"] += 1
        h["net"] += t["net"]
        if t["net"] > 0:
            h["wins"] += 1

    arred = lambda g: {**g, "net": round(g["net"], 2),  # noqa: E731
                       "win_rate": round(g["wins"] / g["n"] * 100, 1) if g["n"] else None}
    return {
        "cells": [arred(c) for c in sorted(celulas.values(), key=lambda c: (c["dow"], c["hour"]))],
        "hours": [arred(h) for h in sorted(horas.values(), key=lambda h: h["hour"])],
    }


def by_duration(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    faixas = [{"label": lab, "max": mx, "n": 0, "wins": 0, "net": 0.0}
              for mx, lab in _DUR_BUCKETS]
    for t in trades:
        if t.get("open") or not t.get("duration_s"):
            continue
        for f in faixas:
            if t["duration_s"] < f["max"]:
                f["n"] += 1
                f["net"] += t["net"]
                if t["net"] > 0:
                    f["wins"] += 1
                break
    saida = []
    for f in faixas:
        f.pop("max")
        saida.append({**f, "net": round(f["net"], 2),
                      "avg": round(f["net"] / f["n"], 2) if f["n"] else None,
                      "win_rate": round(f["wins"] / f["n"] * 100, 1) if f["n"] else None})
    return saida


# ---------------- montagem ----------------


def build(hist: dict[str, Any], since: float | None = None,
          tz_offset: int = 0, balance: float | None = None) -> dict[str, Any]:
    """Relatório completo a partir do histórico já lido.

    `since` corta o QUE É ANALISADO, mas a curva de saldo é reconstruída sobre
    o histórico inteiro antes do corte: um saldo só faz sentido a partir do
    começo da conta, e recortá-lo faria a curva nascer do zero no meio do mês.
    """
    todos = hist.get("trades") or []
    curva_total = equity_curve(hist, balance)

    if since is None:
        trades, loose, curva = todos, (hist.get("loose") or []), curva_total
    else:
        trades = [t for t in todos if _t_ref(t) >= since]
        loose = [x for x in (hist.get("loose") or []) if (x.get("time") or 0) >= since]
        curva = [p for p in curva_total if p[0] >= since]

    return {
        "ok": bool(hist.get("ok")),
        "complete": bool(hist.get("complete")),
        "tz_offset": tz_offset,
        "since": since,
        # KPIs sobre o recorte, mas o drawdown lido na curva do recorte: é o
        # susto que o período trouxe, não o histórico da conta inteira
        "kpi": kpis(trades, loose, curva),
        "equity": curva,
        "days": by_day(trades, loose, tz_offset),
        "baskets": by_basket(trades, tz_offset),
        "symbols": by_symbol(trades),
        "sides": by_side(trades),
        "hours": by_hour(trades, tz_offset),
        "durations": by_duration(trades),
    }
