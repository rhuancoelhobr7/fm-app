"""Fase 3 — ponte de execução com o EA OrderBridge (via arquivos).

O backend NÃO fala com o MT5 diretamente e NÃO calcula ordem nenhuma:
escreve um comando em MQL5/Files/app_cmd/order_request.txt e espera o
order_result.json que o EA responde. Toda a matemática de lote/SL/TP é do
EA (réplica do orçamento ATR).

O alvo pode vir do orçamento ATR (tp_mode=atr, opcionalmente só uma fatia
dele via tp_pct) ou ser um número fixo de pips (tp_mode=manual + tp_pips),
e o stop é opcional (sl=0 → ordens sem SL, perda ilimitada até fechar na
mão; o lote segue dimensionado por TP/RR).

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
from .mt5_switch import logged_state

_KILL_FILE = Path(__file__).resolve().parent.parent / "data" / "kill_switch.json"
# o 1º plano após restart do terminal baixa histórico D1/W1 dos pares e
# pode levar >10s — timeout folgado (o app mostra "montando…" enquanto isso)
_RESULT_TIMEOUT_S = 30.0

CCYS = CCY8   # moedas aceitas em ccy (a lista vive em day.pair_currencies)


def _cmd_dir(files_dir: str) -> Path:
    # .../MQL5/Files/app_state -> app_cmd é irmã (por conta)
    return Path(files_dir).parent / "app_cmd"


def _dir_for(account_id: str | None) -> tuple[str | None, dict[str, Any] | None]:
    """Resolve a conta -> (files_dir, erro). Ordens vão pra pasta dessa conta.

    Contas que dividem terminal (relogin, ver mt5_switch) dividem TAMBÉM o
    app_cmd/: um comando escrito enquanto o terminal está na outra conta seria
    executado NA OUTRA CONTA. Então quem não está logado não passa daqui.
    """
    acc = resolve_account(account_id)
    if acc is None:
        return None, {"ok": False, "stage": "conta", "error": f"conta desconhecida: {account_id}"}
    if not acc.files_dir:
        return None, {"ok": False, "stage": "conta", "error": "conta sem MT5_FILES_DIR configurado"}
    cur = logged_state(acc)["login"]
    if acc.login is not None and cur is not None and int(cur) != int(acc.login):
        return None, {"ok": False, "stage": "conta",
                      "error": f"o terminal está logado na conta {cur}, não na {acc.login} — "
                               "troque a conta no MT5 antes de operar"}
    return acc.files_dir, None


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
    # espelha o kill em CADA conta (cada OrderBridge tem seu app_cmd/kill.txt)
    for acc in get_accounts():
        if not acc.files_dir:
            continue
        try:
            flag = _cmd_dir(acc.files_dir) / "kill.txt"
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
            out["last_result"] = json.loads((_cmd_dir(files_dir) / "order_result.json").read_text())
        except (OSError, json.JSONDecodeError):
            pass
    return out


def plan(account_id: str, ccy: str, direction: str, rr: float, risk_pct: float, tf: str,
         use_sl: bool = True, tp_mode: str = "atr", tp_pips: float = 0.0,
         tp_pct: float = 100.0) -> dict[str, Any]:
    """Monta a cesta (dry-run).

    `tp_mode="atr"` = alvo é o saldo do orçamento ATR no `tf`, ou só `tp_pct`%
    dele (100 = orçamento inteiro; menos = alvo mais curto). `"manual"` = alvo
    fixo de `tp_pips` em todos os pares. Encurtar o alvo NÃO mexe no risco: o
    SL continua em alvo/RR e o lote cresce na mesma proporção, então o risco%
    da cesta é o mesmo — só a distância até o alvo diminui.
    `use_sl=False` manda as ordens SEM stop: o lote continua dimensionado por
    TP/RR, mas essa perda vira só referência.
    """
    if kill_get():
        return {"ok": False, "stage": "plan", "error": "kill switch ativo"}
    files_dir, err = _dir_for(account_id)
    if err:
        return err
    if ccy not in CCYS or direction not in ("buy", "sell"):
        return {"ok": False, "stage": "plan", "error": "ccy/dir inválidos"}
    tp_mode = (tp_mode or "atr").lower()
    if tp_mode not in ("atr", "manual"):
        return {"ok": False, "stage": "plan", "error": "alvo deve ser atr ou manual"}
    if tp_mode == "manual":
        try:
            tp_pips = float(tp_pips)
        except (TypeError, ValueError):
            tp_pips = 0.0
        if not 1.0 <= tp_pips <= 20000.0:
            return {"ok": False, "stage": "plan", "error": "alvo manual deve ser 1..20000 pips"}
        tf = "D1"                       # sem orçamento, o TF não é usado
    else:
        if tf not in ("D1", "W1"):
            return {"ok": False, "stage": "plan", "error": "tf deve ser D1 ou W1"}
        try:
            tp_pct = float(tp_pct)
        except (TypeError, ValueError):
            tp_pct = 0.0
        if not 1.0 <= tp_pct <= 100.0:
            return {"ok": False, "stage": "plan", "error": "% do orçamento deve ser 1..100"}
    risk_pct = min(float(risk_pct), settings.max_risk_pct)
    fields = {"action": "plan", "ccy": ccy, "dir": direction,
              "rr": f"{float(rr):.2f}", "risk_pct": f"{risk_pct:.2f}", "tf": tf,
              "sl": "1" if use_sl else "0", "tp_mode": tp_mode}
    if tp_mode == "manual":
        fields["tp_pips"] = f"{tp_pips:.1f}"
    else:
        fields["tp_pct"] = f"{tp_pct:.1f}"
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
