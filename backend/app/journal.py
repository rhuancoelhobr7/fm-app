"""Fase E — Diário: a nota que explica por que o número foi aquele.

Reports diz *o que* aconteceu; o diário diz *por quê*. O ganho aparece quando
as duas coisas se cruzam: o app soma o resultado dos dias por etiqueta, e aí dá
para ver quanto custa operar apressado em vez de só lembrar que custa.

Duas escalas de 1 a 5 por dia, e elas são diferentes de propósito:

- `mood`      — como eu estava. Não é nota, é contexto.
- `discipline`— se eu segui o plano. Um dia lucrativo com disciplina 2 é um
                dia RUIM que deu certo, e é ele que engana no Reports.

Armazenamento por conta em `backend/data/journal_<conta>.json`, que já está
fora do git (como a curva de equity e o kill switch). Sem imagem na v1 —
armazenamento e sincronização de arquivo são um projeto à parte.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent.parent / "data"

# etiqueta: minúscula, sem espaço, para "Apressado" e "apressado" não virarem
# duas linhas diferentes na soma por etiqueta
_TAG_RE = re.compile(r"[^a-z0-9\-_áàâãéêíóôõúüç]+")
_MAX_TAGS = 12
_MAX_TEXT = 4000


def _file(account_id: str) -> Path:
    seguro = re.sub(r"[^A-Za-z0-9_-]", "_", account_id or "main")
    return _DIR / f"journal_{seguro}.json"


def clean_tags(tags: Any) -> list[str]:
    if not isinstance(tags, (list, tuple)):
        return []
    out: list[str] = []
    for t in tags:
        # só texto: `str(None)` daria a etiqueta "none", e um `True` daria
        # "true" — lixo do cliente não pode virar marca com nome plausível
        if not isinstance(t, str):
            continue
        t = _TAG_RE.sub("-", t.strip().lower()).strip("-")
        if t and t not in out:
            out.append(t)
    return out[:_MAX_TAGS]


def _clean_entry(e: dict[str, Any]) -> dict[str, Any]:
    def escala(v: Any) -> int | None:
        try:
            n = int(v)
        except (TypeError, ValueError):
            return None
        return min(5, max(1, n))

    return {
        "text": str(e.get("text") or "")[:_MAX_TEXT],
        "tags": clean_tags(e.get("tags")),
        "mood": escala(e.get("mood")),
        "discipline": escala(e.get("discipline")),
    }


def _vazia(e: dict[str, Any]) -> bool:
    """Entrada sem nada dentro é apagada em vez de virar linha fantasma."""
    return not e["text"] and not e["tags"] and e["mood"] is None and e["discipline"] is None


def load(account_id: str = "main") -> dict[str, Any]:
    try:
        raw = json.loads(_file(account_id).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"days": {}, "trades": {}}
    if not isinstance(raw, dict):
        return {"days": {}, "trades": {}}
    return {"days": raw.get("days") or {}, "trades": raw.get("trades") or {}}


def save(data: dict[str, Any], account_id: str = "main") -> None:
    _DIR.mkdir(exist_ok=True)
    alvo = _file(account_id)
    fd, tmp = tempfile.mkstemp(dir=_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, alvo)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def put(kind: str, key: str, entry: dict[str, Any], account_id: str = "main") -> dict[str, Any]:
    """Grava (ou apaga, quando vem vazia) a nota de um dia ou de um trade."""
    if kind not in ("days", "trades"):
        raise ValueError("kind tem que ser 'days' ou 'trades'")
    key = str(key).strip()
    if not key:
        raise ValueError("nota sem chave (data ou posição)")
    data = load(account_id)
    limpa = _clean_entry(entry)
    if _vazia(limpa):
        data[kind].pop(key, None)
        limpa = {}
    else:
        data[kind][key] = limpa
    save(data, account_id)
    return limpa


def by_tag(days_report: list[dict[str, Any]], diario: dict[str, Any]) -> list[dict[str, Any]]:
    """Resultado somado por etiqueta de dia.

    É o cruzamento que dá sentido ao diário: "como eu vou nos dias marcados
    `apressado`". Um dia com duas etiquetas conta nas duas — a pergunta é
    "quanto rendem os dias com esta marca", não uma partilha do lucro.
    """
    notas = diario.get("days") or {}
    agg: dict[str, dict[str, Any]] = {}
    for d in days_report:
        nota = notas.get(d["date"])
        if not nota:
            continue
        for t in nota.get("tags") or []:
            g = agg.setdefault(t, {"tag": t, "days": 0, "wins": 0, "net": 0.0})
            g["days"] += 1
            g["net"] += d["net"]
            if d["net"] > 0:
                g["wins"] += 1
    saida = [{**g, "net": round(g["net"], 2),
              "avg": round(g["net"] / g["days"], 2) if g["days"] else None,
              "win_rate": round(g["wins"] / g["days"] * 100, 1) if g["days"] else None}
             for g in agg.values()]
    saida.sort(key=lambda g: g["net"])
    return saida


def merge_days(days_report: list[dict[str, Any]], diario: dict[str, Any]) -> list[dict[str, Any]]:
    """Linhas do Reports + a nota de cada dia, para a tela desenhar de uma vez.

    Dia com nota mas sem trade também aparece: "não operei porque…" é
    informação, e some se a lista vier só do histórico.
    """
    notas = diario.get("days") or {}
    por_data = {d["date"]: dict(d) for d in days_report}
    for data, nota in notas.items():
        por_data.setdefault(data, {"date": data, "net": 0.0, "trades": 0,
                                   "wins": 0, "losses": 0, "cum": None})
    saida = []
    for data in sorted(por_data, reverse=True):
        linha = por_data[data]
        linha["note"] = notas.get(data) or None
        saida.append(linha)
    return saida
