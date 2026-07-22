"""FM App — backend fases 1–2 (somente leitura).

Rotas:
  GET  /api/state    estado fundido dos 3 indicadores
  GET  /api/account  conta + posições (MT5)
  GET  /api/day      fechados de hoje, cestas por moeda, equity intraday
  WS   /ws           push de {state, account, day} a cada 2s
  GET  /             PWA estática (frontend/)

Auth: token em ?token= ou header X-Token para /api/* e /ws.
Estático é livre (o app pede o token na primeira abertura).
"""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from .config import settings
from .day import equity_sample, read_day
from .mt5_client import read_account
from .state_reader import read_state
from . import exec_bridge

_EQ_SAMPLE_S = 30.0


async def _equity_sampler() -> None:
    """Amostra o equity mesmo sem cliente conectado (curva intraday contínua)."""
    while True:
        try:
            acc = await asyncio.to_thread(read_account)
            equity_sample((acc.get("account") or {}).get("equity"))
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


@app.get("/api/state")
async def api_state(request: Request):
    _check_token(_token_from(request))
    return read_state()


@app.get("/api/account")
async def api_account(request: Request):
    _check_token(_token_from(request))
    return read_account()


@app.get("/api/day")
async def api_day(request: Request):
    _check_token(_token_from(request))
    return read_day(read_account())


# ---- fase 3: execução (dry-run, kill switch, exposição, confirmação) ----

@app.get("/api/exec/status")
async def api_exec_status(request: Request):
    _check_token(_token_from(request))
    return exec_bridge.status()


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
    return await asyncio.to_thread(
        exec_bridge.plan, b.get("ccy", ""), b.get("dir", ""),
        float(b.get("rr", 2)), float(b.get("risk_pct", 1)), b.get("tf", "D1"))


@app.post("/api/exec/execute")
async def api_exec_execute(request: Request):
    _check_token(_token_from(request))
    b = await request.json()
    account = read_account()
    return await asyncio.to_thread(
        exec_bridge.execute, b.get("plan_id", ""),
        account.get("positions") or [], b.get("ccy", ""))


@app.post("/api/exec/close")
async def api_exec_close(request: Request):
    _check_token(_token_from(request))
    b = await request.json()
    return await asyncio.to_thread(exec_bridge.close_basket, b.get("ccy", ""))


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
    last_sig = None
    last_push = 0.0
    try:
        while True:
            account = read_account()
            state = read_state()
            sig = _payload_sig(state, account)
            now = asyncio.get_event_loop().time()
            if sig != last_sig or (now - last_push) >= _WS_HEARTBEAT_S:
                payload = {"state": state, "account": account, "day": read_day(account)}
                await ws.send_text(json.dumps(payload))
                last_sig, last_push = sig, now
            await asyncio.sleep(_WS_POLL_S)
    except WebSocketDisconnect:
        pass


app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
