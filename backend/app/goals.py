"""Fase D — Metas: as regras da mesa viram números do dia de hoje.

Regra como DADO, não como código: cada mesa é um formulário, não um patch.
Continua somente leitura — este módulo calcula e não manda ordem nenhuma
(a trava de execução está desenhada em `docs/ECOSSISTEMA.md` §5.4 e não foi
implementada por decisão).

Tudo roda no **líquido** (regra 6 do CLAUDE.md). A mesa olha a variação de
saldo, e a variação de saldo já levou comissão, swap e taxa: contar dia válido
ou consistência no bruto é contar um dinheiro que nunca esteve na conta.

As duas contas que este arquivo existe para fazer:

- `days_left` — o menor número de dias na minha meta que ainda faltam para
  satisfazer TODAS as regras ao mesmo tempo.
- `day_cap` — o teto de hoje: o maior resultado que ainda não aumenta o
  `days_left`. É o número que evita o erro clássico, o dia bom demais que
  empurra o saque para longe.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent.parent / "data"
_FILE = _DIR / "challenges.json"

_DD_BASIS = ("static", "trailing", "eod_trailing")

# valores default de um desafio — o formulário pode omitir qualquer um
_RULES_DEFAULT: dict[str, Any] = {
    "profit_target_pct": None,        # alvo de lucro (fase de desafio)
    "min_total_profit_pct": None,     # lucro mínimo acumulado
    "min_trading_days": None,         # nº de dias válidos
    "min_day_profit_pct": None,       # o que faz um dia CONTAR como válido
    "consistency_max_day_pct": None,  # melhor dia < X% do lucro total
    "max_daily_loss_pct": None,
    "max_total_loss_pct": None,
    "max_trade_loss_pct": None,       # perda máx. de UM trade (quebra dura)
    "drawdown_basis": "static",
    "deadline_days": None,
    "payout_cycle_days": None,
}

_PLAN_DEFAULT: dict[str, Any] = {"daily_target": 0.0, "rr": 2.0, "max_risk_pct": 1.0}


def normalize(ch: dict[str, Any]) -> dict[str, Any]:
    """Preenche o que faltar e conserta o que veio fora de faixa."""
    out = {
        "id": str(ch.get("id") or "").strip(),
        "label": str(ch.get("label") or "").strip() or "Desafio",
        "firm": str(ch.get("firm") or "").strip(),
        "account_id": str(ch.get("account_id") or "").strip(),
        "goal": ch.get("goal") if ch.get("goal") in ("payout", "challenge") else "payout",
        "start_balance": float(ch.get("start_balance") or 0.0),
        "start_date": str(ch.get("start_date") or "").strip(),
        # fuso em HORAS onde o dia da mesa corta. 0 = como o MT5 mostra.
        "tz_offset_h": float(ch.get("tz_offset_h") or 0.0),
        "rules": {**_RULES_DEFAULT, **(ch.get("rules") or {})},
        "plan": {**_PLAN_DEFAULT, **(ch.get("plan") or {})},
        "manual_days": list(ch.get("manual_days") or []),
        "archived": bool(ch.get("archived")),
    }
    if out["rules"].get("drawdown_basis") not in _DD_BASIS:
        out["rules"]["drawdown_basis"] = "static"
    return out


# ---------------- persistência ----------------


def load() -> list[dict[str, Any]]:
    try:
        raw = json.loads(_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    lista = raw.get("challenges") if isinstance(raw, dict) else raw
    if not isinstance(lista, list):
        return []
    return [normalize(c) for c in lista if isinstance(c, dict)]


def save(chs: list[dict[str, Any]]) -> None:
    """Escrita atômica: um desafio é configuração que dói perder."""
    _DIR.mkdir(exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"challenges": chs}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _FILE)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def upsert(ch: dict[str, Any]) -> dict[str, Any]:
    ch = normalize(ch)
    if not ch["id"]:
        raise ValueError("desafio sem id")
    chs = load()
    for i, c in enumerate(chs):
        if c["id"] == ch["id"]:
            chs[i] = ch
            break
    else:
        chs.append(ch)
    save(chs)
    return ch


def delete(cid: str) -> bool:
    chs = load()
    restantes = [c for c in chs if c["id"] != cid]
    if len(restantes) == len(chs):
        return False
    save(restantes)
    return True


# ---------------- as duas contas ----------------


def days_left(total: float, best: float, valid: int, *, meta: float,
              need_days: int, min_total: float, limite: float | None) -> int | None:
    """Menor nº de dias na meta que ainda faltam para cumprir TODAS as regras.

    Cada regra vira um piso de `k`, e o que vale é o maior deles:

    - dias válidos:    k >= need_days - valid
    - lucro mínimo:    T + k·M >= min_total
    - consistência:    max(B, M) < L·(T + k·M)  →  k > (max(B,M)/L − T)/M

    Sobre a consistência: o `1/L` é 5 quando o limite é 20%, e o tracker
    original usava a constante "5 dias" nas duas contas por coincidência
    numérica. São coisas diferentes — uma mesa com 10 dias mínimos e limite de
    25% quebraria essa conta. Aqui `need_days` e `limite` são independentes.
    """
    if meta <= 0:
        return None
    k = max(0, need_days - valid)
    if min_total > 0:
        k = max(k, math.ceil((min_total - total) / meta))
    if limite and limite > 0:
        alvo = max(best, meta) / limite
        # estrito: o melhor dia tem que ficar ABAIXO do limite, não igual
        k = max(k, math.floor((alvo - total) / meta + 1e-9) + 1)
    return max(0, k)


def day_cap(total: float, best: float, valid: int, *, meta: float,
            need_days: int, min_total: float, limite: float | None) -> float | None:
    """Maior resultado de hoje que ainda NÃO aumenta o `days_left`.

    Com `k` dias faltando, hoje mais (k−1) dias na meta dão um total de
    `T + x + (k−1)·M`. A consistência exige `x / (T + x + (k−1)·M) < L`, que
    resolvido em x dá `x < L·(T + (k−1)·M) / (1 − L)`.

    Esse limite é ABERTO: bater o valor exato já reprova (a regra pede
    estritamente abaixo). Um teto que não se pode alcançar é inútil na tela,
    então o retorno é o maior valor **em centavos** que ainda passa — dá para
    mirar nele sem medo.
    """
    if not limite or limite <= 0 or meta <= 0:
        return None
    k = days_left(total, best, valid, meta=meta, need_days=need_days,
                  min_total=min_total, limite=limite)
    if k is None or k < 1:
        return None
    base = total + (k - 1) * meta
    bruto = limite * base / (1 - limite)
    if bruto <= 0:
        return 0.0
    cap = math.floor(bruto * 100) / 100
    # o piso do centavo pode cair em cima do limite: desce mais um
    if base + cap > 0 and cap / (base + cap) >= limite:
        cap = round(cap - 0.01, 2)
    return max(0.0, cap)


def _proximo_dia_util(d: date, n: int) -> date:
    """`n` dias de pregão à frente (pula sábado e domingo)."""
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


# ---------------- avaliação ----------------


def _br(v: float) -> str:
    """Dinheiro em pt-BR dentro das NOTAS do checklist.

    O resto da tela é formatado no front, mas a nota é texto pronto vindo daqui
    — e `f"{v:,.2f}"` do Python é o formato inglês, então saía "9,750.95" no
    meio de uma tela que escreve "9.750,95" em todo o resto.
    """
    return f"{v:,.2f}".translate(str.maketrans({",": ".", ".": ","}))


def _check(cid: str, label: str, ok: bool, current: Any, need: Any,
           note: str = "", unit: str = "money") -> dict:
    """`unit` diz à tela COMO formatar: dinheiro tem centavos, contagem de dias
    não. "2,00 / 5,00 dias válidos" é número certo escrito errado."""
    return {"id": cid, "label": label, "ok": ok, "current": current,
            "need": need, "note": note, "unit": unit}


def evaluate(ch: dict[str, Any], dias: list[dict[str, Any]],
             account: dict[str, Any] | None = None,
             hoje: str | None = None) -> dict[str, Any]:
    """Estado do desafio a partir das linhas de dia já recortadas e ordenadas.

    `dias`: [{date, net, trades, manual}] — o `net` já é o líquido do dia,
    custo avulso incluído (é o que o saldo andou).
    """
    ch = normalize(ch)
    r, plano = ch["rules"], ch["plan"]
    sb = ch["start_balance"]
    pct = lambda v: (sb * v / 100.0) if (v and sb) else 0.0  # noqa: E731

    min_dia = pct(r["min_day_profit_pct"])
    min_total = pct(r["min_total_profit_pct"])
    alvo_lucro = pct(r["profit_target_pct"])
    lim_diario = pct(r["max_daily_loss_pct"])
    lim_total = pct(r["max_total_loss_pct"])
    lim_trade = pct(r["max_trade_loss_pct"])
    limite_cons = (r["consistency_max_day_pct"] / 100.0) if r["consistency_max_day_pct"] else None
    need_days = int(r["min_trading_days"] or 0)
    meta = float(plano["daily_target"] or 0.0)

    acc = (account or {}).get("account") or {}
    equity = acc.get("equity")
    balance = acc.get("balance")
    flutuante = acc.get("profit") or 0.0

    # ---- linhas de dia, acumulado e validade ----
    linhas: list[dict[str, Any]] = []
    total = 0.0
    best = 0.0
    validos = 0
    for d in sorted(dias, key=lambda x: x["date"]):
        net = round(float(d.get("net") or 0.0), 2)
        total = round(total + net, 2)
        best = max(best, net)
        # dia válido é uma régua de LUCRO: dia negativo não conta, e ainda
        # derruba o acumulado — é o "custa dobrado" do tracker
        valido = bool(min_dia) and net >= min_dia
        if valido:
            validos += 1
        linhas.append({
            "date": d["date"], "net": net, "trades": d.get("trades", 0),
            "manual": bool(d.get("manual")), "valid": valido, "cum": total,
            "share_pct": round(net / total * 100, 1) if total > 0 and net > 0 else None,
            "worst": d.get("worst"),
        })

    # pior trade ISOLADO do período: a régua de "perda máx. por trade" é por
    # posição, não por dia. Numa cesta de 7 pernas o dia pode caber no limite
    # com uma perna sozinha estourando — e é ela que quebra a conta.
    piores = [x["worst"] for x in linhas if x.get("worst") is not None]
    pior_trade = round(min(piores), 2) if piores else None

    hoje = hoje or (linhas[-1]["date"] if linhas else "")
    linha_hoje = next((x for x in linhas if x["date"] == hoje), None)
    net_hoje = linha_hoje["net"] if linha_hoje else 0.0
    best_pct = round(best / total * 100, 1) if total > 0 else None

    # ---- checklist: uma linha por regra CONFIGURADA ----
    checks: list[dict[str, Any]] = []
    if alvo_lucro:
        checks.append(_check(
            "profit_target", f"Alvo de lucro ({r['profit_target_pct']}%)",
            total >= alvo_lucro, round(total, 2), round(alvo_lucro, 2),
            "" if total >= alvo_lucro else f"faltam {_br(alvo_lucro - total)}"))
    if min_total:
        checks.append(_check(
            "min_total", f"Lucro mínimo ({r['min_total_profit_pct']}%)",
            total >= min_total, round(total, 2), round(min_total, 2),
            "" if total >= min_total else f"faltam {_br(min_total - total)}"))
    if need_days:
        checks.append(_check(
            "min_days", f"{need_days} dias válidos", validos >= need_days,
            validos, need_days,
            "" if validos >= need_days
            else f"faltam {need_days - validos} dia(s) com ≥ {_br(min_dia)}", "count"))
    if limite_cons:
        ok_c = best_pct is not None and best_pct < r["consistency_max_day_pct"] - 1e-9
        checks.append(_check(
            "consistency", f"Melhor dia < {r['consistency_max_day_pct']}% do total",
            bool(ok_c), best_pct, r["consistency_max_day_pct"],
            "" if ok_c else f"melhor dia {_br(best)}", "pct"))

    # ---- drawdown ----
    # o piso muda com a base: estático nasce do saldo inicial e não se move;
    # trailing sobe junto com o pico e nunca desce (por isso um dia bom
    # APERTA a folga no dia seguinte, que é o que pega gente desprevenida)
    pico_eod = max([sb] + [sb + x["cum"] for x in linhas]) if linhas else sb
    pico_eq = max(pico_eod, equity or 0.0)
    base = r["drawdown_basis"]
    if not lim_total:
        piso = None
    elif base == "trailing":
        piso = pico_eq - lim_total
    elif base == "eod_trailing":
        piso = pico_eod - lim_total
    else:
        piso = sb - lim_total

    ref_eq = equity if equity is not None else (sb + total)
    folga_total = round(ref_eq - piso, 2) if piso is not None else None
    # perda de hoje já inclui o flutuante das posições abertas: a mesa mede a
    # equity, não espera eu fechar
    perdido_hoje = -min(0.0, net_hoje + flutuante)
    folga_hoje = round(lim_diario - perdido_hoje, 2) if lim_diario else None

    if lim_total:
        ok_dd = folga_total is not None and folga_total > 0
        # No trailing, o piso sobe com o PICO DE EQUITY — e o app não vê o pico
        # intradiário de dias já fechados (só o saldo no fim do dia e a equity
        # de agora). Se em algum dia a flutuação subiu e voltou, o piso real da
        # mesa é mais alto que este, ou seja: esta folga erra para o lado
        # OTIMISTA. Dizer isso na tela é o mínimo — o número não dá para
        # consertar sem amostrar equity o pregão inteiro.
        nota = "" if ok_dd else "limite estourado"
        if ok_dd and base in ("trailing", "eod_trailing"):
            nota = "piso estimado — o pico intradiário de dias passados não é visível"
        checks.append(_check("max_total_loss",
                             f"Perda máx. total ({r['max_total_loss_pct']}%, {base})",
                             ok_dd, folga_total, 0, nota))
    if lim_diario:
        ok_dd = folga_hoje is not None and folga_hoje > 0
        checks.append(_check("max_daily_loss",
                             f"Perda máx. do dia ({r['max_daily_loss_pct']}%)",
                             ok_dd, folga_hoje, 0,
                             "" if ok_dd else "limite do dia estourado"))
    if lim_trade:
        # quebra dura em várias mesas: não é "folga", é um trade que já
        # aconteceu. Sem trade no período ainda não há o que reprovar.
        ok_t = pior_trade is None or pior_trade > -lim_trade
        checks.append(_check("max_trade_loss",
                             f"Perda máx. por trade ({r['max_trade_loss_pct']}%)",
                             ok_t, pior_trade, round(-lim_trade, 2),
                             "" if ok_t else "um trade sozinho passou do limite"))

    # ---- saldo inicial descasado da conta ----
    # Um preset traz `start_balance` já preenchido (50k, no caso da Oracle). Se
    # ele apontar para uma conta de outro tamanho, TODAS as réguas saem em
    # dinheiro errado e o drawdown acusa quebra que não existe. A tela precisa
    # dizer "confira o saldo", e não "você estourou o limite" — são problemas
    # opostos e a segunda mensagem manda fechar posição à toa.
    implicito = round(balance - total, 2) if balance is not None else None
    descasado = bool(implicito is not None and sb > 0
                     and abs(implicito - sb) > sb * 0.2)
    if descasado:
        checks.append(_check(
            "config", "Saldo inicial confere com a conta", False,
            round(sb, 2), implicito,
            f"a conta sugere {_br(implicito)} — corrija o desafio ou a conta ligada"))

    # ---- prazo ----
    prazo_restante = None
    if r["deadline_days"] and ch["start_date"]:
        try:
            fim = datetime.strptime(ch["start_date"], "%Y-%m-%d").date() + \
                timedelta(days=int(r["deadline_days"]))
            prazo_restante = (fim - date.today()).days
            checks.append(_check("deadline", f"Prazo ({r['deadline_days']} dias)",
                                 prazo_restante > 0, prazo_restante, 0,
                                 f"até {fim.isoformat()}", "count"))
        except ValueError:
            pass

    # ---- metas do dia ----
    # O alvo de lucro é uma régua a mais no "quantos dias faltam": mirar só o
    # lucro mínimo deixaria o desafio de fase sempre dizendo "0 dias".
    piso_lucro = max(min_total, alvo_lucro)
    k = days_left(total, best, validos, meta=meta, need_days=need_days,
                  min_total=piso_lucro, limite=limite_cons)
    teto = day_cap(total, best, validos, meta=meta, need_days=need_days,
                   min_total=piso_lucro, limite=limite_cons)

    # stop do dia: o menor entre a minha meta e o que a mesa ainda deixa
    # perder hoje — mirar a meta não adianta se o limite da mesa vem antes
    stop = None
    if meta or folga_hoje is not None:
        cands = [v for v in (meta or None, folga_hoje) if v is not None and v > 0]
        stop = -round(min(cands), 2) if cands else None

    eta = None
    if k is not None and k > 0:
        eta = _proximo_dia_util(date.today(), k).isoformat()

    # ---- status ----
    QUEBRAS = ("max_total_loss", "max_daily_loss", "max_trade_loss")
    violado = any(not c["ok"] for c in checks if c["id"] in QUEBRAS)
    tudo_ok = bool(checks) and all(c["ok"] for c in checks)
    if descasado:
        # vem ANTES de "violado" de propósito: com o saldo errado a quebra é
        # aritmética do desafio mal preenchido, não risco de verdade
        status = "config"
    elif violado:
        status = "violado"
    elif tudo_ok and (k == 0 or k is None):
        status = "liberado"
    elif (folga_hoje is not None and lim_diario and folga_hoje < lim_diario * 0.25) or \
         (folga_total is not None and lim_total and folga_total < lim_total * 0.25):
        status = "atencao"
    else:
        status = "ok"

    # Progresso é "quantas das exigências já cumpri", não "quanto lucrei".
    # Medir só o lucro daria 100% com o dobro do alvo e três regras falhando —
    # que é exatamente o desafio que ainda não libera saque nenhum.
    # As travas de perda ficam de fora: são restrição, não meta a alcançar.
    METAS = ("profit_target", "min_total", "min_days", "consistency", "deadline")
    metas = [c for c in checks if c["id"] in METAS]
    progresso = round(sum(1 for c in metas if c["ok"]) / len(metas), 4) if metas else None
    alvo_prog = alvo_lucro or min_total or 0.0
    progresso_lucro = round(min(1.0, total / alvo_prog), 4) if alvo_prog > 0 else None

    return {
        "id": ch["id"], "label": ch["label"], "firm": ch["firm"],
        "goal": ch["goal"], "start_balance": sb, "start_date": ch["start_date"],
        "days": linhas,
        "totals": {
            "profit": round(total, 2),
            "best_day": round(best, 2),
            "best_day_pct": best_pct,
            "valid_days": validos,
            "traded_days": len(linhas),
            "today": round(net_hoje, 2),
            "floating": round(flutuante, 2),
            "balance": balance,
            "equity": equity,
            "peak_eod": round(pico_eod, 2),
            "dd_floor": round(piso, 2) if piso is not None else None,
        },
        "checks": checks,
        "targets": {
            "day_target": meta or None,
            "day_cap": round(teto, 2) if teto is not None else None,
            "day_stop": stop,
            "days_left": k,
            "eta_date": eta,
            "deadline_left": prazo_restante,
            "dd_room_today": folga_hoje,
            "dd_room_total": folga_total,
            "min_day": round(min_dia, 2) if min_dia else None,
        },
        "progress": progresso,
        "progress_profit": progresso_lucro,
        "checks_done": sum(1 for c in metas if c["ok"]),
        "checks_total": len(metas),
        "status": status,
    }


def state(ch: dict[str, Any], dias_report: list[dict[str, Any]],
          account: dict[str, Any] | None = None,
          hoje: str | None = None) -> dict[str, Any]:
    """Junta as linhas de dia do Reports com os dias lançados à mão.

    O recorte por `start_date` é aqui: o desafio começou numa data, e trade
    anterior a ela pertence a outra conta ou a outro ciclo.
    """
    ch = normalize(ch)
    ini = ch["start_date"]
    dias = [{"date": d["date"], "net": d["net"], "trades": d["trades"],
             "worst": d.get("worst"), "manual": False}
            for d in dias_report if not ini or d["date"] >= ini]
    vistos = {d["date"] for d in dias}
    for m in ch["manual_days"]:
        data = str(m.get("date") or "")
        if not data or data in vistos or (ini and data < ini):
            continue
        dias.append({"date": data, "net": float(m.get("net") or 0.0),
                     "trades": 0, "manual": True})
    return evaluate(ch, dias, account, hoje)
