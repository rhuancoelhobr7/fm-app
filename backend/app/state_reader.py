"""Lê e funde os JSONs escritos pelos indicadores em MQL5/Files/app_state/.

Tolerante a escrita parcial: se o parse falhar, mantém o último estado bom.
Cada fonte carrega `age_s` (idade do arquivo) e `stale` (acima do limite).
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .config import settings

SOURCES = {
    "css": ("css_state.json", lambda: settings.stale_css),
    "ifm": ("ifm_state.json", lambda: settings.stale_ifm),
    "atr": ("atr_state.json", lambda: settings.stale_atr),
}

_last_good: dict[str, dict[str, Any]] = {}


def _mock_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "mock"


def _base_dir() -> Path:
    if settings.mock:
        return _mock_dir()
    return Path(settings.mt5_files_dir)


def read_state() -> dict[str, Any]:
    base = _base_dir()
    now = time.time()
    out: dict[str, Any] = {"ts": now, "mock": settings.mock, "sources": {}}

    for key, (fname, stale_fn) in SOURCES.items():
        path = base / fname
        entry: dict[str, Any] = {"ok": False, "stale": True, "age_s": None, "data": None}
        try:
            mtime = path.stat().st_mtime
            raw = path.read_text(encoding="utf-8", errors="replace")
            data = json.loads(raw)
            _last_good[key] = data
            age = 0.0 if settings.mock else max(0.0, now - mtime)
            entry.update(ok=True, data=data, age_s=round(age, 1), stale=age > stale_fn())
        except (FileNotFoundError, OSError):
            if key in _last_good:
                entry.update(ok=True, data=_last_good[key], stale=True)
        except json.JSONDecodeError:
            # escrita parcial pega no meio — usa o último bom, tenta de novo no próximo tick
            if key in _last_good:
                entry.update(ok=True, data=_last_good[key], stale=False)
        out["sources"][key] = entry

    return out
