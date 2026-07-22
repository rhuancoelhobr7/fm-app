"""FM App — backend fase 1 (somente leitura).

Rotas:
  GET  /api/state    estado fundido dos 3 indicadores
  GET  /api/account  conta + posições (MT5)
  WS   /ws           push de {state, account} a cada 2s
  GET  /             PWA estática (frontend/)

Auth: token em ?token= ou header X-Token para /api/* e /ws.
Estático é livre (o app pede o token na primeira abertura).
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from .config import settings
from .mt5_client import read_account
from .state_reader import read_state

app = FastAPI(title="FM App", docs_url=None, redoc_url=None)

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


@app.get("/api/ping")
async def api_ping(request: Request):
    _check_token(_token_from(request))
    return {"ok": True}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    token = ws.query_params.get("token")
    if token != settings.api_token:
        await ws.close(code=4401)
        return
    await ws.accept()
    try:
        while True:
            payload = {"state": read_state(), "account": read_account()}
            await ws.send_text(json.dumps(payload))
            await asyncio.sleep(2.0)
    except WebSocketDisconnect:
        pass


app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
