"""FM App — backend fases 1–2 (somente leitura).

Rotas:
  GET  /api/state    estado fundido dos 3 indicadores
  GET  /api/account  conta + posições (MT5)
  GET  /api/day      fechados de hoje, cestas por moeda, equity intraday
  GET  /api/history  trades do histórico (bruto/custo/líquido) + conferência
  GET  /api/reports  estatística agregada do período (KPIs, dia, cesta, par…)
  /api/goals/*       desafios de mesa: cadastro, presets e avaliação
  /api/journal       notas por dia (e por trade) + soma por etiqueta
  GET  /api/diag     diagnóstico: idade dos estados, papéis dos terminais, execução
  WS   /ws           push de {state, account, day} a cada 2s
  GET  /             PWA estática (frontend/)

Auth: token em ?token= ou header X-Token para /api/* e /ws.
Estático é livre (o app pede o token na primeira abertura).
"""
from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings, get_accounts, resolve_account
from .day import equity_sample, read_day
from .history import read_history, reconcile, totals as history_totals
from . import goals, goals_presets, journal, reports
from .mt5_client import read_account
from .state_reader import read_state
from . import exec_bridge

_EQ_SAMPLE_S = 30.0


def _versao() -> str:
    """Commit que este backend está rodando.

    Existe para responder "atualizou?" sem SSH: o Config mostra este número ao
    lado do que o app carregou. Se o backend está novo e a tela está velha, o
    problema é o cache do PWA, não o deploy — que foi exatamente a dúvida que
    motivou isto.
    """
    try:
        import subprocess
        raiz = Path(__file__).resolve().parent.parent.parent
        out = subprocess.run(["git", "-C", str(raiz), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=3)
        return out.stdout.strip() or "?"
    except Exception:
        return "?"


_VERSAO = _versao()


async def _equity_sampler() -> None:
    """Amostra o equity de TODAS as contas (curva intraday contínua, por conta)."""
    while True:
        for acc in get_accounts():
            try:
                a = await asyncio.to_thread(read_account, acc.trade, acc.id)
                equity_sample((a.get("account") or {}).get("equity"), acc.id)
            except Exception:
                pass
        await asyncio.sleep(_EQ_SAMPLE_S)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    exec_bridge.kill_sync()   # espelha o kill switch persistido no MT5
    sampler = asyncio.create_task(_equity_sampler())
    yield
    sampler.cancel()


app = FastAPI(title="FM App", docs_url=None, redoc_url=None, lifespan=lifespan)

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"


def _check_token(token: str | None) -> None:
    if token != settings.api_token:
        raise HTTPException(status_code=401, detail="token inválido")


def _token_from(request: Request) -> str | None:
    return request.query_params.get("token") or request.headers.get("x-token")


def _acc_from(request: Request):
    """Conta selecionada via ?account=id (default = a primeira configurada)."""
    return resolve_account(request.query_params.get("account"))


@app.get("/api/accounts")
async def api_accounts(request: Request):
    _check_token(_token_from(request))
    # `split` = dados de um terminal, conta/ordens de outro (§3b do setup)
    return {"accounts": [{"id": a.id, "label": a.label, "split": a.split}
                         for a in get_accounts()]}


@app.get("/api/state")
async def api_state(request: Request):
    _check_token(_token_from(request))
    acc = _acc_from(request)
    return read_state(acc.data if acc else None)


@app.get("/api/account")
async def api_account(request: Request):
    _check_token(_token_from(request))
    acc = _acc_from(request)
    out = read_account(acc.trade if acc else None, acc.id if acc else None)
    if acc:
        out["account_id"], out["label"] = acc.id, acc.label
    return out


@app.get("/api/day")
async def api_day(request: Request):
    _check_token(_token_from(request))
    acc = _acc_from(request)
    acc_id = acc.id if acc else "main"
    account = read_account(acc.trade if acc else None, acc.id if acc else None)
    day_data = read_day(account, acc_id)
    _, week = _prop_and_week(acc_id, account, day_data)
    return {**day_data, "week": week}


# ---- fase B: histórico ----

# janelas aceitas em ?range=. "all" (padrão) devolve tudo que o terminal tem.
_RANGES = {"7d": 7, "30d": 30, "90d": 90, "180d": 180, "365d": 365}


@app.get("/api/history")
async def api_history(request: Request):
    """Trades do histórico, já com bruto/custo/líquido separados.

    `range` corta só a LISTA de trades; `totals` e a conferência continuam
    valendo sobre o histórico inteiro — conferir um recorte contra o saldo
    atual da conta acusaria uma diferença que não existe.
    """
    _check_token(_token_from(request))
    acc = _acc_from(request)
    acc_id = acc.id if acc else "main"
    hist = read_history(acc.trade if acc else None, acc_id)
    account = read_account(acc.trade if acc else None, acc_id)
    balance = ((account.get("account") or {}).get("balance"))

    rng = (request.query_params.get("range") or "all").lower()
    trades, cash, loose = hist["trades"], hist["cash"], hist["loose"]
    if rng in _RANGES:
        floor = time.time() - _RANGES[rng] * 86400
        trades = [t for t in trades if (t["close_time"] or t["open_time"] or 0) >= floor]
        cash = [c for c in cash if (c["time"] or 0) >= floor]
        loose = [x for x in loose if (x["time"] or 0) >= floor]

    return {**hist, "account_id": acc_id, "range": rng,
            "trades": trades, "cash": cash, "loose": loose,
            "range_totals": history_totals(trades, cash, loose),
            "reconcile": reconcile(hist, balance)}


@app.get("/api/reports")
async def api_reports(request: Request):
    """Estatística do período, pronta para desenhar.

    `tz` (horas) é o fuso em que se quer contar o dia; 0 = UTC. O timestamp do
    deal vem no horário do SERVIDOR MT5 (UTC+2/+3), então o corte real é
    `tz − offset do servidor` — sem isso o dia seria o do broker, e um trade
    das 22h UTC apareceria no dia seguinte.
    """
    _check_token(_token_from(request))
    acc = _acc_from(request)
    acc_id = acc.id if acc else "main"
    hist = read_history(acc.trade if acc else None, acc_id)
    account = read_account(acc.trade if acc else None, acc_id)
    balance = (account.get("account") or {}).get("balance")

    rng = (request.query_params.get("range") or "30d").lower()
    since = time.time() - _RANGES[rng] * 86400 if rng in _RANGES else None

    # ONDE O DIA CORTA. Sem `?tz=` explícito, o padrão é o fuso do DESAFIO
    # desta conta — não UTC.
    #
    # Era aqui que as duas telas discordavam: o Metas fatia o dia no
    # `tz_offset_h` do desafio (o fuso em que a mesa conta), e o Reports caía
    # num zero fixo. Mesmo dinheiro, meia-noite em lugar diferente: o total
    # fechava certinho e nenhuma linha da tabela batia — o melhor dia do
    # Reports era um, o do Metas era outro, e só o do Metas casava com a mesa.
    tz_q = request.query_params.get("tz")
    tz_src = "query"
    if tz_q is None:
        tz_h, tz_src = _tz_do_desafio(acc_id)
    else:
        try:
            tz_h = float(tz_q)
        except ValueError:
            tz_h, tz_src = 0.0, "invalid"
    tz_offset = int(tz_h * 3600)

    srv = int(account.get("server_utc_offset") or 0)
    out = reports.build(hist, since=since, tz_offset=tz_offset - srv, balance=balance)
    prop = _prop_summary(acc_id, account, hist)
    return {**out, "account_id": acc_id, "range": rng, "balance": balance,
            "tz": tz_offset, "tz_source": tz_src, "server_utc_offset": srv,
            "reconcile": reconcile(hist, balance), "prop": prop}


def _active_challenge(acc_id: str) -> dict | None:
    """Desafio de mesa ativo vinculado à conta (ou o primeiro sem amarra)."""
    try:
        chs = [c for c in goals.load() if not c.get("archived")]
    except Exception:
        return None
    for c in chs:
        if (c.get("account_id") or "") == acc_id:
            return c
    for c in chs:
        if not c.get("account_id"):
            return c
    return None


def _prop_summary(acc_id: str, account: dict, hist: dict | None = None,
                  _dias_hoje: tuple[dict | None, list[dict], str] | None = None) -> dict | None:
    """Resumo em tempo real da mesa proprietária para Topbar, Trade e Reports."""
    if _dias_hoje is not None:
        ch, dias, hoje = _dias_hoje
    else:
        ch, dias, hoje = _chal_days(acc_id, account, hist)
    if not ch:
        return None
    st = goals.state(ch, dias, account, hoje)
    r = ch.get("rules") or {}
    return {
        "id": st["id"],
        "label": st["label"],
        "firm": st["firm"],
        "goal": st["goal"],
        "status": st["status"],
        "start_balance": st["start_balance"],
        "tz_offset_h": st.get("tz_offset_h", 0),
        "drawdown_basis": r.get("drawdown_basis", "static"),
        "consistency_max_day_pct": r.get("consistency_max_day_pct"),
        "max_daily_loss_pct": r.get("max_daily_loss_pct"),
        "max_total_loss_pct": r.get("max_total_loss_pct"),
        "max_trade_loss_pct": r.get("max_trade_loss_pct"),
        "min_day_profit_pct": r.get("min_day_profit_pct"),
        "min_total_profit_pct": r.get("min_total_profit_pct"),
        "payout_caps": st.get("payout_caps"),
        "totals": st["totals"],
        "targets": st["targets"],
        "checks_done": st["checks_done"],
        "checks_total": st["checks_total"],
    }


def _chal_days(acc_id: str, account: dict, hist: dict | None = None) -> tuple[dict | None, list[dict], str]:
    ch = _active_challenge(acc_id)
    if hist is None:
        acc = resolve_account(acc_id)
        hist = read_history(acc.trade if acc else None, acc_id)
    tz_h = float(ch.get("tz_offset_h") or 0) if ch else _tz_do_desafio(acc_id)[0]
    tz_mesa = int(tz_h * 3600)
    tz_trade = tz_mesa - int(account.get("server_utc_offset") or 0)
    dias = reports.by_day(hist.get("trades") or [], hist.get("loose") or [], tz_trade)
    hoje = reports.day_key(time.time(), tz_mesa)
    return ch, dias, hoje


def _prop_and_week(acc_id: str, account: dict, day_data: dict | None = None,
                   hist: dict | None = None) -> tuple[dict | None, dict]:
    ctx = _chal_days(acc_id, account, hist)
    _, dias, hoje = ctx
    prop = _prop_summary(acc_id, account, hist, _dias_hoje=ctx)
    min_day = (prop.get("targets") or {}).get("min_day") if prop else None
    floating = float((account.get("account") or {}).get("profit") or 0.0)
    week = reports.week_summary(dias, hoje, day_data=day_data, floating=floating, min_day=min_day)
    return prop, week


def _tz_do_desafio(acc_id: str) -> tuple[float, str]:
    """Fuso em que o dia corta para esta conta, tirado do desafio dela.

    Um desafio amarrado à conta manda; senão, um desafio sem conta amarrada
    (o caso de quem só tem um). Sem desafio nenhum, UTC — que é o que o app
    sempre fez. Devolve também DE ONDE veio, porque a tela precisa poder
    dizer em que calendário aqueles dias foram somados.
    """
    try:
        chs = [c for c in goals.load() if not c.get("archived")]
    except Exception:                      # config quebrada não derruba o Reports
        return 0.0, "utc"
    for c in chs:
        if (c.get("account_id") or "") == acc_id:
            return float(c.get("tz_offset_h") or 0.0), "challenge"
    for c in chs:
        if not c.get("account_id"):
            return float(c.get("tz_offset_h") or 0.0), "challenge"
    return 0.0, "utc"


# ---- fase D: metas (desafios de mesa) ----


def _goal_state(ch: dict, request: Request) -> dict:
    """Avalia UM desafio contra a conta que ele acompanha.

    O desafio manda na conta (`account_id`), não a aba: um desafio da conta B
    tem que continuar certo enquanto a tela mostra a conta A.

    Sem `account_id` o desafio segue a conta ATIVA — que é o que o formulário
    promete ("— a conta ativa —"). Antes isso caía num `resolve_account(None)`,
    que devolve a PRIMEIRA conta configurada: com uma conta só dá no mesmo, com
    duas o desafio da mesa era avaliado contra o histórico da outra conta, sem
    nada na tela dizendo isso.
    """
    vinculo = str(ch.get("account_id") or "")
    amarrada = resolve_account(vinculo) if vinculo else None
    acc = amarrada or _acc_from(request)
    acc_id = acc.id if acc else "main"
    hist = read_history(acc.trade if acc else None, acc_id)
    account = read_account(acc.trade if acc else None, acc_id)
    # DOIS relógios diferentes, e confundi-los era o bug:
    #   - o timestamp do deal vem no horário do SERVIDOR MT5 (UTC+2/+3);
    #   - `time.time()` é UTC de verdade.
    # `tz_offset_h` do desafio é o fuso em que a MESA conta o dia (0 = UTC).
    # Para o trade, converte servidor→UTC→mesa; para "hoje", só UTC→mesa.
    tz_mesa = int(float(ch.get("tz_offset_h") or 0) * 3600)
    tz_trade = tz_mesa - int(account.get("server_utc_offset") or 0)
    dias = reports.by_day(hist.get("trades") or [], hist.get("loose") or [], tz_trade)
    hoje = reports.day_key(time.time(), tz_mesa)
    out = goals.state(ch, dias, account, hoje)
    out["account_id"] = acc_id
    out["account_label"] = acc.label if acc else acc_id
    # amarrado a uma conta que sumiu do accounts.json: os números abaixo são
    # de OUTRA conta, e isso precisa aparecer na tela — número certo de conta
    # errada tem a mesma cara de número certo
    out["account_missing"] = vinculo if (vinculo and amarrada is None) else None
    out["account_bound"] = bool(vinculo)
    out["history_ok"] = bool(hist.get("ok"))
    out["server_utc_offset"] = account.get("server_utc_offset")
    out["reconcile"] = reconcile(hist, (account.get("account") or {}).get("balance"))
    return out


def _goals_da_conta(chs: list[dict], acc_id: str, existentes: set[str]) -> list[dict]:
    """Os desafios que pertencem à conta selecionada. Três casos, todos aparecem:

      - amarrado a ESTA conta (`account_id == acc_id`) — o caso normal quando
        se opera duas mesas: as regras de uma não são as da outra;
      - sem conta amarrada — segue a conta ativa (quem só tem uma conta nunca
        preencheu esse campo, e o app não pode passar a esconder o desafio dele);
      - amarrado a uma conta que não existe mais (renomeada, removida) — some da
        conta certa e não apareceria em nenhuma outra, ficando sem tela por onde
        reamarrar. Aparece em todas, marcado, até alguém consertar.
    """
    return [c for c in chs
            if (c.get("account_id") or "") in ("", acc_id)
            or (c.get("account_id") or "") not in existentes]


@app.get("/api/goals")
async def api_goals(request: Request):
    _check_token(_token_from(request))
    acc = _acc_from(request)
    acc_id = acc.id if acc else "main"
    existentes = {a.id for a in get_accounts()}
    chs = _goals_da_conta(goals.load(), acc_id, existentes)
    return {"account_id": acc_id,
            "account_label": acc.label if acc else acc_id,
            "accounts_total": len(existentes),
            "challenges": chs,
            "states": [_goal_state(c, request) for c in chs if not c.get("archived")]}


@app.get("/api/goals/presets")
async def api_goals_presets(request: Request):
    _check_token(_token_from(request))
    return {"presets": goals_presets.PRESETS}


@app.post("/api/goals")
async def api_goals_save(request: Request):
    _check_token(_token_from(request))
    body = await request.json()
    try:
        ch = goals.upsert(body)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "challenge": ch, "state": _goal_state(ch, request)}


@app.delete("/api/goals/{cid}")
async def api_goals_delete(cid: str, request: Request):
    _check_token(_token_from(request))
    return {"ok": goals.delete(cid)}


# ---- fase E: diário ----


@app.get("/api/journal")
async def api_journal(request: Request):
    """Notas + as linhas de dia do período, já casadas.

    A soma por etiqueta vem junto: é o cruzamento que dá sentido ao diário
    ("quanto rendem os dias marcados `apressado`"), e fazer isso no front
    exigiria o histórico inteiro na mão do navegador.
    """
    _check_token(_token_from(request))
    acc = _acc_from(request)
    acc_id = acc.id if acc else "main"
    hist = read_history(acc.trade if acc else None, acc_id)

    rng = (request.query_params.get("range") or "90d").lower()
    trades, loose = hist.get("trades") or [], hist.get("loose") or []
    if rng in _RANGES:
        floor = time.time() - _RANGES[rng] * 86400
        trades = [t for t in trades if (t["close_time"] or t["open_time"] or 0) >= floor]
        loose = [x for x in loose if (x["time"] or 0) >= floor]

    account = read_account(acc.trade if acc else None, acc_id)
    dias = reports.by_day(trades, loose, -int(account.get("server_utc_offset") or 0))
    diario = journal.load(acc_id)
    return {"account_id": acc_id, "range": rng,
            "days": journal.merge_days(dias, diario),
            "tags": journal.by_tag(dias, diario),
            "trade_notes": diario.get("trades") or {}}


@app.post("/api/journal")
async def api_journal_save(request: Request):
    _check_token(_token_from(request))
    acc = _acc_from(request)
    body = await request.json()
    try:
        entry = journal.put(body.get("kind") or "days", body.get("key") or "",
                            body.get("entry") or {}, acc.id if acc else "main")
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "entry": entry}


# ---- fase E: diagnóstico ----


@app.get("/api/diag")
async def api_diag(request: Request):
    """Por que o painel está DESATUALIZADO — sem precisar ir ao servidor.

    Junta o que hoje está espalhado: idade de cada arquivo de estado, qual
    terminal serve os dados e qual serve as ordens, e o estado da execução.
    """
    _check_token(_token_from(request))
    contas = []
    for a in get_accounts():
        estado = read_state(a.data)
        conta = read_account(a.trade, a.id)
        fontes = {k: {"ok": v["ok"], "stale": v["stale"], "age_s": v["age_s"]}
                  for k, v in (estado.get("sources") or {}).items()}
        hist = read_history(a.trade, a.id)
        acc = conta.get("account") or {}
        contas.append({
            "id": a.id, "label": a.label,
            "data_dir": a.data, "trade_dir": a.trade, "split": a.split,
            "connected": bool(conta.get("connected")),
            "login": acc.get("login"), "server": acc.get("server"),
            "sources": fontes,
            # o offset do servidor é a causa mais provável de "meu dia não
            # bateu": ver o número na tela evita adivinhação
            "server_utc_offset": conta.get("server_utc_offset"),
            "history": {"ok": hist.get("ok"), "age_s": hist.get("age_s"),
                        "complete": hist.get("complete"),
                        "deals_total": hist.get("deals_total")},
            "exec": exec_bridge.status(a.id),
        })
    return {
        "mock": settings.mock,
        "version": _VERSAO,
        "stale_limits": {"css": settings.stale_css, "ifm": settings.stale_ifm,
                         "atr": settings.stale_atr, "account": settings.stale_account},
        "exec_enabled": settings.exec_enabled,
        "max_risk_pct": settings.max_risk_pct,
        "max_open_pairs_per_ccy": settings.max_open_pairs_per_ccy,
        "accounts": contas,
    }


# ---- export: linhas do CSS em PNG (pasta em backend/exports/) ----

@app.post("/api/export/css")
async def api_export_css(request: Request):
    """Gera os PNGs das linhas do CSS e devolve o manifesto da pasta.

    Síncrono de propósito: são poucas imagens (um TF x uma moeda) e o app
    mostra o resultado na hora. A importação do Pillow é preguiçosa para não
    pesar o start do backend por causa de uma tela.
    """
    _check_token(_token_from(request))
    acc = _acc_from(request)
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="corpo JSON inválido")

    def _ts(name: str) -> float:
        v = body.get(name)
        if not isinstance(v, (int, float)) or v <= 0:
            raise HTTPException(status_code=400, detail=f"{name} inválido")
        return float(v)

    t_from, t_to = _ts("from"), _ts("to")
    if t_to <= t_from:
        raise HTTPException(status_code=400, detail="o fim precisa ser depois do início")

    try:
        from .css_export import export_css, ExportError
    except ImportError:
        raise HTTPException(status_code=503,
                            detail="Pillow não instalado no backend (pip install pillow)")

    try:
        # Pillow é CPU puro: fora do event loop, senão o WS congela enquanto
        # as imagens são desenhadas (são ~70 PNGs, alguns segundos).
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(
            export_css, acc.data if acc else None, t_from, t_to,
            ccys=body.get("ccys") or None,
            tfs=body.get("tfs") or None,
            shift=int(body.get("shift") or 0),
            account=acc.id if acc else "",
        )
    except ExportError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---- fase 3: execução (dry-run, kill switch, exposição, confirmação) ----

@app.get("/api/exec/status")
async def api_exec_status(request: Request):
    _check_token(_token_from(request))
    acc = _acc_from(request)
    return exec_bridge.status(acc.id if acc else None)


@app.post("/api/exec/kill")
async def api_exec_kill(request: Request):
    _check_token(_token_from(request))
    body = await request.json()
    exec_bridge.kill_set(bool(body.get("engaged")))
    return {"kill": exec_bridge.kill_get()}


@app.post("/api/exec/plan")
async def api_exec_plan(request: Request):
    _check_token(_token_from(request))
    b = await request.json()
    use_sl = b.get("sl", True)
    if isinstance(use_sl, str):
        use_sl = use_sl.lower() not in ("0", "false", "off")
    else:
        use_sl = bool(use_sl)

    use_tp = b.get("use_tp", b.get("tp", True))
    if isinstance(use_tp, str):
        use_tp = use_tp.lower() not in ("0", "false", "off")
    else:
        use_tp = bool(use_tp)

    return await asyncio.to_thread(
        exec_bridge.plan,
        account_id=b.get("account", ""),
        ccy=b.get("ccy", ""),
        direction=b.get("dir", ""),
        rr=float(b.get("rr", 2)),
        risk_pct=float(b.get("risk_pct", 1)),
        tf=b.get("tf", "D1"),
        use_sl=use_sl,
        tp_mode=b.get("tp_mode", "atr"),
        tp_pips=float(b.get("tp_pips", 0)),
        tp_pct=float(b.get("tp_pct", 100)),
        open_offset=float(b.get("open_offset", 0)),
        size_mode=b.get("size_mode", "risk"),
        target_money=float(b.get("target_money", 0)),
        use_tp=use_tp,
        pairs=b.get("pairs", None),
        sl_mode=b.get("sl_mode", None),
        sl_tf=b.get("sl_tf", "H1"),
        sl_period=int(b.get("sl_period", 14)),
        sl_mult=float(b.get("sl_mult", 1.5)),
    )


@app.post("/api/exec/execute")
async def api_exec_execute(request: Request):
    _check_token(_token_from(request))
    b = await request.json()
    acc = resolve_account(b.get("account"))
    account = read_account(acc.trade if acc else None, acc.id if acc else None)
    return await asyncio.to_thread(
        exec_bridge.execute, b.get("account", ""), b.get("plan_id", ""),
        account.get("positions") or [], b.get("ccy", ""))


@app.post("/api/exec/close")
async def api_exec_close(request: Request):
    _check_token(_token_from(request))
    b = await request.json()
    return await asyncio.to_thread(exec_bridge.close_basket, b.get("account", ""), b.get("ccy", ""))


@app.get("/api/ping")
async def api_ping(request: Request):
    _check_token(_token_from(request))
    return {"ok": True}


def _payload_sig(state: dict, account: dict) -> tuple:
    """Assinatura barata p/ detectar mudança real (evita reenviar frame igual).
    Muda quando um exporter reescreve (ts do dado) ou o P&L/posições mexem."""
    parts = []
    for key in ("css", "ifm", "atr"):
        d = (state.get("sources", {}).get(key) or {}).get("data")
        parts.append(d.get("ts") if isinstance(d, dict) else None)
    acc = account.get("account") or {}
    parts.append((acc.get("equity"), acc.get("profit"), acc.get("balance")))
    parts.append(tuple(p.get("ticket") for p in (account.get("positions") or [])))
    return tuple(parts)


# Cadência do WS: verifica os arquivos a cada POLL s e empurra na hora que
# mudam; um HEARTBEAT garante que a idade/staleness na tela continua viva.
_WS_POLL_S = 0.3
_WS_HEARTBEAT_S = 2.0


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    token = ws.query_params.get("token")
    if token != settings.api_token:
        await ws.close(code=4401)
        return
    await ws.accept()
    acc = resolve_account(ws.query_params.get("account"))
    # os dois papéis podem estar em terminais diferentes (ver config.Account)
    data_dir = acc.data if acc else None
    trade_dir = acc.trade if acc else None
    acc_id = acc.id if acc else "main"
    last_sig = None
    last_push = 0.0
    cached_prop = None
    cached_week = None
    last_prop_ts = 0.0
    try:
        while True:
            account = read_account(trade_dir, acc_id)
            if acc:
                account["account_id"], account["label"] = acc.id, acc.label
            state = read_state(data_dir)
            sig = _payload_sig(state, account)
            now = asyncio.get_event_loop().time()
            if sig != last_sig or (now - last_push) >= _WS_HEARTBEAT_S:
                day_data = read_day(account, acc_id)
                if sig != last_sig or (now - last_prop_ts) >= 5.0 or cached_week is None:
                    cached_prop, cached_week = _prop_and_week(acc_id, account, day_data)
                    last_prop_ts = now
                payload = {"account_id": acc_id, "state": state,
                           "account": account, "day": day_data,
                           "week": cached_week, "prop": cached_prop}
                await ws.send_text(json.dumps(payload))
                last_sig, last_push = sig, now
            await asyncio.sleep(_WS_POLL_S)
    except WebSocketDisconnect:
        pass


@app.get("/sw.js")
async def _service_worker():
    return FileResponse(
        FRONTEND_DIR / "sw.js",
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/")
@app.get("/index.html")
async def _index_html():
    return FileResponse(
        FRONTEND_DIR / "index.html",
        media_type="text/html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


# PNGs do export do CSS. Estático e sem token: imagem não carrega header de
# auth e a pasta fica no mesmo perímetro do app (Tailscale). O caminho carrega
# o período no nome, então dá para abrir no celular e guardar.
from .css_export import EXPORTS_DIR as _EXPORTS_DIR

_EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/exports", StaticFiles(directory=str(_EXPORTS_DIR)), name="exports")

app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
