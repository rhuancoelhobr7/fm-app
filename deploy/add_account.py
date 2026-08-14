#!/usr/bin/env python3
"""Acrescenta (ou atualiza) uma conta no backend/accounts.json — com cuidado.

Esse arquivo guarda `password`/`password_env` das contas, então aqui nada é
sobrescrito às cegas: entrada existente só muda com --force, e mesmo assim
preservando os campos que este script não conhece (senha, wine_prefix, login,
server...). A escrita é atômica (tmp + replace), com backup .bak e modo 600.

Uso:  add_account.py <id> <label> <files_dir> [--force] [--file CAMINHO]
Saída: 0 gravou | 1 erro | 2 id já existe (sem --force)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "backend" / "accounts.json"


def load(path: Path) -> list[dict]:
    """Lê o accounts.json. Arquivo ausente/vazio = lista vazia; lixo = erro."""
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return []
    if not raw:
        return []
    data = json.loads(raw)
    if not isinstance(data, list) or any(not isinstance(a, dict) for a in data):
        raise ValueError("accounts.json não é uma lista de objetos")
    return data


def merge(accounts: list[dict], acc_id: str, label: str, files_dir: str,
          force: bool = False) -> tuple[list[dict], str]:
    """Devolve (lista nova, o que foi feito). Não muda a lista recebida."""
    out = [dict(a) for a in accounts]
    for i, a in enumerate(out):
        if a.get("id") == acc_id:
            if not force:
                raise KeyError(acc_id)
            # só os campos desta chamada; senha e cia. ficam onde estão
            out[i] = {**a, "label": label, "files_dir": files_dir}
            return out, "atualizada"
    out.append({"id": acc_id, "label": label, "files_dir": files_dir})
    return out, "acrescentada"


def save(path: Path, accounts: list[dict]) -> None:
    """Grava atômico, com backup e permissão fechada (o arquivo tem senha)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_suffix(path.suffix + ".bak")
        backup.write_bytes(path.read_bytes())
        os.chmod(backup, 0o600)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(accounts, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(path)
    os.chmod(path, 0o600)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="acrescenta uma conta no accounts.json")
    p.add_argument("id")
    p.add_argument("label")
    p.add_argument("files_dir")
    p.add_argument("--force", action="store_true", help="atualiza se o id já existir")
    p.add_argument("--file", type=Path, default=DEFAULT_FILE)
    args = p.parse_args(argv)

    try:
        accounts = load(args.file)
    except (json.JSONDecodeError, ValueError) as e:
        print(f"add_account: {args.file} ilegível ({e}) — arrume à mão antes", file=sys.stderr)
        return 1
    try:
        novo, acao = merge(accounts, args.id, args.label, args.files_dir, args.force)
    except KeyError:
        print(f"add_account: a conta '{args.id}' já existe em {args.file}\n"
              "             use --force pra atualizar (senha e demais campos são preservados)",
              file=sys.stderr)
        return 2
    save(args.file, novo)
    print(f"add_account: conta '{args.id}' {acao} ({len(novo)} no total)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
