"""Fase 3 — ponte de execução com o EA OrderBridge (via arquivos).

O backend NÃO fala com o MT5 diretamente e NÃO calcula ordem nenhuma:
escreve um comando em MQL5/Files/app_cmd/order_request.txt e espera o
order_result.json que o EA responde. Toda a matemática de lote/SL/TP é do
EA (réplica do orçamento ATR).

O alvo pode vir do orçamento ATR (tp_mode=atr, opcionalmente uma fatia
dele via tp_pct, agora podendo passar de 100% até 500%) ou ser um número
fixo de pips (tp_mode=manual + tp_pips).

O take profit e o stop loss são ambos opcionais e independentes:
 - sl=0 (use_sl=False): ordens sem SL (perda destravada até fechar na mão).
 - tp=0 (use_tp=False): ordens sem TP (saída de lucro na mão; permite
   adicionar stop loss mas sem take profit, dimensionado pela ref. ATR/RR).
 - pairs: lista ou CSV de pares FX G8 para isolar pares específicos da cesta.

O TAMANHO do lote vem de um dos dois (size_mode): risco% da conta
(size_mode=risk + risk_pct, o clássico) ou um alvo em dinheiro
(size_mode=money + target_money: "quero buscar 300"), aí o risco é
consequência (alvo/RR) — e o EA ainda o clampa em max_risk_pct.

Camadas de segurança (regra 3 do CLAUDE.md):
 (a) dry-run: plan() nunca executa; execute() é chamada separada.
 (b) kill switch persistido em backend/data/kill_switch.json e espelhado
     em app_cmd/kill.txt — com ele ativo o EA recusa TUDO.
 (c) exposição: recusa execute/close se a moeda já tem posições demais.
 (d) confirmação: o frontend só chama execute após confirmação explícita.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from .config import settings, get_accounts, resolve_account
from .day import CCY8, pair_currencies

_KILL_FILE = Path(__file__).resolve().parent.parent / "data" / "kill_switch.json"
# o 1º plano após restart do terminal baixa histórico D1/W1 dos pares e
# pode levar >10s — timeout folgado (o app mostra "montando…" enquanto isso)
_RESULT_TIMEOUT_S = 30.0

CCYS = CCY8   # moedas aceitas em ccy (a lista vive em day.pair_currencies)


def _cmd_dir(files_dir: str) -> Path:
    # .../MQL5/Files/app_state -> app_cmd é irmã (por conta)
    return Path(files_dir).parent / "app_cmd"


def _dir_for(account_id: str | None) -> tuple[str | None, dict[str, Any] | None]:
    """Resolve a conta -> (pasta de EXECUÇÃO, erro).

    É o `trade_dir`: a conta pode ler indicadores de outro terminal, mas ordem
    só vai pra onde o dinheiro está (ver config.Account).
    """
    acc = resolve_account(account_id)
    if acc is None:
        return None, {"ok": False, "stage": "conta", "error": f"conta desconhecida: {account_id}"}
    if not acc.trade:
        return None, {"ok": False, "stage": "conta",
                      "error": "conta sem terminal de execução (trade_dir/files_dir)"}
    return acc.trade, None


# ---------------- kill switch (GLOBAL: para TODAS as contas) ----------------

def kill_get() -> bool:
    try:
        return bool(json.loads(_KILL_FILE.read_text())["engaged"])
    except (OSError, json.JSONDecodeError, KeyError):
        return False


def kill_set(engaged: bool) -> None:
    _KILL_FILE.parent.mkdir(exist_ok=True)
    _KILL_FILE.write_text(json.dumps({"engaged": engaged, "ts": time.time()}))
    _mirror_kill(engaged)


def _mirror_kill(engaged: bool) -> None:
    # espelha o kill em CADA conta (cada OrderBridge tem seu app_cmd/kill.txt);
    # o EA vive no terminal de execução, então o espelho vai no trade_dir
    for acc in get_accounts():
        if not acc.trade:
            continue
        try:
            flag = _cmd_dir(acc.trade) / "kill.txt"
            if engaged:
                flag.parent.mkdir(parents=True, exist_ok=True)
                flag.write_text("KILL")
            elif flag.exists():
                flag.unlink()
        except OSError:
            pass


def kill_sync() -> None:
    """No boot: garante que o espelho no MT5 reflete o estado persistido."""
    _mirror_kill(kill_get())


# ---------------- comando/resposta ----------------

def _write_request(files_dir: str, fields: dict[str, Any]) -> str:
    d = _cmd_dir(files_dir)
    d.mkdir(parents=True, exist_ok=True)
    rid = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    lines = [f"id={rid}"] + [f"{k}={v}" for k, v in fields.items()]
    tmp = d / "order_request.txt.tmp"
    tmp.write_text("\n".join(lines) + "\n", encoding="ascii")
    tmp.replace(d / "order_request.txt")
    return rid


def _wait_result(files_dir: str, rid: str, timeout: float = _RESULT_TIMEOUT_S) -> dict[str, Any]:
    path = _cmd_dir(files_dir) / "order_result.json"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if data.get("id") == rid:
                return data
        except (OSError, json.JSONDecodeError):
            pass
        time.sleep(0.25)
    return {"id": rid, "ok": False, "stage": "timeout",
            "error": "EA não respondeu a tempo — confira se o OrderBridge está num gráfico "
                     "com AutoTrading ligado; se o terminal acabou de abrir, o 1º cálculo "
                     "baixa histórico: tente de novo"}


# ---------------- exposição (camada c, lado backend) ----------------

def open_pairs_of_ccy(positions: list[dict[str, Any]], ccy: str) -> int:
    """Posições abertas que têm `ccy` numa das pontas (só pares G8).

    Sem o filtro G8 um BTCUSD/XAUUSD contava como par de USD e podia sozinho
    estourar o max_open_pairs_per_ccy, bloqueando uma cesta USD legítima.
    """
    n = 0
    for p in positions:
        cc = pair_currencies(p.get("symbol", ""))
        if cc and ccy in cc:
            n += 1
    return n


def _non_fx_legs(result: Any) -> list[str]:
    """Pernas do plano fora do universo G8 — checagem cruzada backend × EA.

    O EA já recusa não-G8 ao montar e de novo antes de cada ordem, mas as
    duas bases são separadas (e o .ex5 em uso pode ser mais velho que este
    código). Se um plano chegar aqui com cripto/metal dentro, ele morre no
    backend em vez de virar ordem.
    """
    if not isinstance(result, dict):
        return []
    plan_blk = result.get("plan")
    legs = plan_blk.get("legs") if isinstance(plan_blk, dict) else None
    if not isinstance(legs, list):
        return []
    bad = []
    for leg in legs:
        sym = str(leg.get("sym", "")) if isinstance(leg, dict) else ""
        if pair_currencies(sym) is None:
            bad.append(sym or "?")
    return bad


# ---------------- ações ----------------

def status(account_id: str | None = None) -> dict[str, Any]:
    out = {"kill": kill_get(), "exec_enabled": settings.exec_enabled,
           "max_risk_pct": settings.max_risk_pct,
           "max_open_pairs_per_ccy": settings.max_open_pairs_per_ccy,
           "last_result": None}
    files_dir, _ = _dir_for(account_id)
    if files_dir:
        try:
            p = _cmd_dir(files_dir) / "order_result.json"
            if p.exists():
                out["last_result"] = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            pass
    return out


def plan(account_id: str, ccy: str, direction: str, rr: float, risk_pct: float, tf: str,
         use_sl: bool = True, tp_mode: str = "atr", tp_pips: float = 0.0,
         tp_pct: float = 100.0, open_offset: float = 0.0, size_mode: str = "risk",
         target_money: float = 0.0, use_tp: bool = True,
         pairs: list[str] | str | None = None,
         sl_mode: str | None = None, sl_tf: str = "H1",
         sl_period: int = 14, sl_mult: float = 1.5) -> dict[str, Any]:
    """Monta a cesta (dry-run).

    `tp_mode="atr"` = alvo é o saldo do orçamento ATR no `tf`, ou `tp_pct`%
    dele (100 = orçamento inteiro; pode ser menor ou maior que 100%, até 500%).
    `"manual"` = alvo fixo de `tp_pips` em todos os pares. Encurtar ou alongar o alvo
    NÃO mexe no risco: o SL continua em alvo/RR e o lote se ajusta na proporção
    inversa, então o risco% da cesta é o mesmo.
    `use_sl=False` manda as ordens SEM stop: o lote continua dimensionado por
    TP/RR, mas essa perda vira só referência.
    `use_tp=False` manda as ordens SEM take profit: permite operar com stop loss
    mas sem alvo automático, com saída no lucro manual.
    `pairs` (opcional) permite isolar pares específicos da moeda (ex.: ["NZDUSD"] ou "NZDUSD,NZDJPY").

    `size_mode="risk"` dimensiona o lote pelo `risk_pct` da conta; `"money"`
    dimensiona por `target_money` (ganho da cesta SE o alvo bater) e deixa o
    risco cair onde cair — alvo/RR. O teto `max_risk_pct` continua valendo
    nos dois: no modo money quem encolhe é o alvo (o EA devolve
    `target_capped`), porque o risco é que não pode passar.
    """
    if kill_get():
        return {"ok": False, "stage": "plan", "error": "kill switch ativo"}
    files_dir, err = _dir_for(account_id)
    if err:
        return err
    if ccy not in CCYS or direction not in ("buy", "sell"):
        return {"ok": False, "stage": "plan", "error": "ccy/dir inválidos"}
    sl_mode = (sl_mode or ("rr" if use_sl else "off")).lower()
    if sl_mode not in ("rr", "atr", "off"):
        return {"ok": False, "stage": "plan", "error": "modo de SL deve ser rr, atr ou off"}
    if sl_mode == "off":
        use_sl = False
    elif sl_mode == "atr":
        use_sl = True
        sl_tf = (sl_tf or "H1").upper()
        if sl_tf not in ("M5", "M15", "M30", "H1", "H4", "D1"):
            return {"ok": False, "stage": "plan", "error": "sl_tf inválido"}
        try:
            sl_period = int(sl_period)
            sl_mult = float(sl_mult)
        except (TypeError, ValueError):
            return {"ok": False, "stage": "plan", "error": "parâmetros de SL ATR inválidos"}
        if not 2 <= sl_period <= 100 or not 0.2 <= sl_mult <= 10.0:
            return {"ok": False, "stage": "plan", "error": "sl_period (2..100) ou sl_mult (0.2..10) fora do intervalo"}

    tp_mode = (tp_mode or "atr").lower()
    if tp_mode == "opening":
        tp_mode = "open"
    if tp_mode not in ("atr", "manual", "open", "rr"):
        return {"ok": False, "stage": "plan", "error": "alvo deve ser atr, open, manual ou rr"}
    if tp_mode == "rr":
        if sl_mode != "atr":
            return {"ok": False, "stage": "plan", "error": "alvo SL × RR requer SL por ATR rolante"}
        tf = "D1"                       # sem orçamento, o TF não é usado
    elif tp_mode == "manual":
        try:
            tp_pips = float(tp_pips)
        except (TypeError, ValueError):
            tp_pips = 0.0
        if not 1.0 <= tp_pips <= 20000.0:
            return {"ok": False, "stage": "plan", "error": "alvo manual deve ser 1..20000 pips"}
        tf = "D1"                       # sem orçamento, o TF não é usado
    elif tp_mode == "open":
        if tf not in ("D1", "W1"):
            return {"ok": False, "stage": "plan", "error": "tf deve ser D1 ou W1"}
        try:
            open_offset = float(open_offset)
        except (TypeError, ValueError):
            return {"ok": False, "stage": "plan", "error": "offset da abertura deve ser -50..200 pips"}
        if not -50.0 <= open_offset <= 200.0:
            return {"ok": False, "stage": "plan", "error": "offset da abertura deve ser -50..200 pips"}
    else:
        if tf not in ("D1", "W1"):
            return {"ok": False, "stage": "plan", "error": "tf deve ser D1 ou W1"}
        try:
            tp_pct = float(tp_pct)
        except (TypeError, ValueError):
            tp_pct = 0.0
        if not 1.0 <= tp_pct <= 500.0:
            return {"ok": False, "stage": "plan", "error": "% do orçamento deve ser 1..500"}
    size_mode = (size_mode or "risk").lower()
    if size_mode not in ("risk", "money"):
        return {"ok": False, "stage": "plan", "error": "tamanho deve ser risk ou money"}
    if size_mode == "money":
        try:
            target_money = float(target_money)
        except (TypeError, ValueError):
            target_money = 0.0
        if not 1.0 <= target_money <= 1_000_000.0:
            return {"ok": False, "stage": "plan", "error": "alvo em dinheiro deve ser 1..1000000"}
    risk_pct = min(float(risk_pct), settings.max_risk_pct)
    fields = {"action": "plan", "ccy": ccy, "dir": direction,
              "rr": f"{float(rr):.2f}", "risk_pct": f"{risk_pct:.2f}", "tf": tf,
              "sl": "1" if use_sl else "0", "sl_mode": sl_mode,
              "tp": "1" if use_tp else "0",
              "tp_mode": tp_mode, "size_mode": size_mode}
    if sl_mode == "atr":
        fields["sl_tf"] = sl_tf
        fields["sl_period"] = str(sl_period)
        fields["sl_mult"] = f"{sl_mult:.2f}"
    if size_mode == "money":
        # o teto de risco vira teto do alvo (alvo/RR <= max_risk_pct) — quem tem
        # a equity é o EA, então o clamp mora lá; aqui só vai o número pedido
        fields["target_money"] = f"{target_money:.2f}"
    if tp_mode == "manual":
        fields["tp_pips"] = f"{tp_pips:.1f}"
    elif tp_mode == "open":
        fields["open_offset"] = f"{open_offset:.1f}"
    else:
        fields["tp_pct"] = f"{tp_pct:.1f}"
    if pairs:
        if isinstance(pairs, list):
            pairs_clean = [str(p).strip() for p in pairs if p and str(p).strip()]
        elif isinstance(pairs, str):
            pairs_clean = [p.strip() for p in pairs.split(",") if p.strip()]
        else:
            pairs_clean = []
        if pairs_clean:
            for p in pairs_clean:
                cc = pair_currencies(p)
                if not cc:
                    return {"ok": False, "stage": "plan", "error": f"par fora do universo G8: {p}"}
                if ccy not in cc:
                    return {"ok": False, "stage": "plan", "error": f"par {p} não pertence à cesta {ccy}"}
            fields["pairs"] = ",".join(pairs_clean)
    rid = _write_request(files_dir, fields)
    res = _wait_result(files_dir, rid)
    bad = _non_fx_legs(res)
    if bad:
        return {"ok": False, "stage": "plan",
                "error": "plano recusado: perna fora do universo G8 — " + ", ".join(bad)}
    return res


def execute(account_id: str, plan_id: str, positions: list[dict[str, Any]], ccy: str) -> dict[str, Any]:
    if kill_get():
        return {"ok": False, "stage": "execute", "error": "kill switch ativo"}
    if not settings.exec_enabled:
        return {"ok": False, "stage": "execute",
                "error": "execução desligada (EXEC_ENABLED=0 no .env)"}
    files_dir, err = _dir_for(account_id)
    if err:
        return err
    n_open = open_pairs_of_ccy(positions, ccy)
    if n_open > settings.max_open_pairs_per_ccy:
        return {"ok": False, "stage": "execute",
                "error": f"exposição: {n_open} posições já abertas em pares de {ccy} "
                         f"(máx {settings.max_open_pairs_per_ccy})"}
    rid = _write_request(files_dir, {"action": "execute", "plan_id": plan_id})
    return _wait_result(files_dir, rid, timeout=20.0)


def close_basket(account_id: str, ccy: str) -> dict[str, Any]:
    if kill_get():
        return {"ok": False, "stage": "close", "error": "kill switch ativo"}
    if not settings.exec_enabled:
        return {"ok": False, "stage": "close",
                "error": "execução desligada (EXEC_ENABLED=0 no .env)"}
    files_dir, err = _dir_for(account_id)
    if err:
        return err
    if ccy not in CCYS:
        return {"ok": False, "stage": "close", "error": "ccy inválida"}
    rid = _write_request(files_dir, {"action": "close_basket", "ccy": ccy})
    return _wait_result(files_dir, rid, timeout=20.0)
