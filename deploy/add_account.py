#!/usr/bin/env python3
"""Acrescenta (ou atualiza) uma conta no backend/accounts.json — com cuidado.

É a configuração real do usuário: nada é sobrescrito às cegas. Entrada que já
existe só muda com --force, e mesmo assim preservando os campos que este script
não conhece. A escrita é atômica (tmp + replace), com backup .bak e modo 600.

Uso:  add_account.py <id> <label> <files_dir> [--force] [--file CAMINHO]
      add_account.py <id> <label> --data-dir A --trade-dir B   (papéis separados)
      add_account.py --discover [--write] [--force] [prefixo...]
Saída: 0 gravou | 1 erro | 2 id já existe (sem --force)

Uma conta do app pode ler os indicadores de UM terminal e mandar as ordens
pra OUTRO (`--data-dir`/`--trade-dir`): dados do broker com mais histórico,
ordens na corretora onde o dinheiro está. Os dois aceitam o caminho da pasta
`app_state`, o caminho do prefixo Wine, o id de uma conta que já está no
accounts.json (a pasta do papel pedido), ou o id de um terminal que o
`--discover` achou. Somar só a corretora de execução ao que já existe é:

    add_account.py corretora "Corretora X" --data-dir main --trade-dir <novo>

`--discover` varre os prefixos Wine da máquina (`~/.wine*`, mais os que você
passar) atrás de terminais MT5 já instalados e mostra o que achou — inclusive
de qual conta cada um está exportando, lendo o `account_state.json`. Com
`--write`, registra todos de uma vez. É o caminho pra apontar o app pra
terminais que já existem, sem procurar caminho na mão.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "backend" / "accounts.json"


def normalize(data: object) -> list[dict]:
    """Formas aceitas do accounts.json -> lista de contas.

    O formato canônico é uma LISTA de objetos, mas escrever à mão convida às
    variações abaixo — todas sem ambiguidade, então valem:
      [ {...}, {...} ]                    canônico
      { "accounts": [ ... ] }             embrulhado (igual à resposta da API)
      { "id": "main", ... }               uma conta só, sem a lista
      { "main": {...}, "b": {...} }       mapa id -> conta
    O mesmo conjunto vale no backend (`config.normalize_accounts`) — os dois
    têm que aceitar exatamente as mesmas formas, senão o script grava um
    arquivo que o app não lê (test_accounts_format cobre isso).
    """
    if isinstance(data, list):
        if all(isinstance(a, dict) for a in data):
            return data
        raise ValueError("a lista tem item que não é objeto {…}")
    if isinstance(data, dict):
        if isinstance(data.get("accounts"), list):
            return normalize(data["accounts"])
        if "id" in data:
            return [data]
        if data and all(isinstance(v, dict) for v in data.values()):
            return [{"id": k, **v} for k, v in data.items()]
    tipo = {list: "lista", dict: "objeto"}.get(type(data), type(data).__name__)
    raise ValueError(f"esperava uma lista de contas, veio {tipo}")


def load(path: Path) -> list[dict]:
    """Lê o accounts.json. Arquivo ausente/vazio = lista vazia; lixo = erro."""
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return []
    if not raw:
        return []
    return normalize(json.loads(raw))


def merge(accounts: list[dict], acc_id: str, label: str, dirs: dict[str, str],
          force: bool = False) -> tuple[list[dict], str]:
    """Devolve (lista nova, o que foi feito). Não muda a lista recebida.

    `dirs` é {"files_dir": X} (um terminal só) ou {"data_dir": A, "trade_dir": B}
    (papéis separados). Trocar de forma limpa a outra: um `files_dir` esquecido
    ao lado de `data_dir`/`trade_dir` viraria fallback silencioso.
    """
    out = [dict(a) for a in accounts]
    campos = {"label": label, **dirs}
    for i, a in enumerate(out):
        if a.get("id") == acc_id:
            if not force:
                raise KeyError(acc_id)
            # só os campos desta chamada; o resto da entrada fica como está
            novo = {**a, **campos}
            for morto in (("files_dir",) if "data_dir" in dirs else ("data_dir", "trade_dir")):
                novo.pop(morto, None)
            out[i] = novo
            return out, "atualizada"
    out.append({"id": acc_id, **campos})
    return out, "acrescentada"


def save(path: Path, accounts: list[dict]) -> None:
    """Grava atômico, com backup — é a configuração viva do backend."""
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


# ---------------- descoberta de terminais já instalados ----------------

MT5_REL = Path("drive_c") / "Program Files" / "MetaTrader 5"
APP_STATE_REL = MT5_REL / "MQL5" / "Files" / "app_state"


def _id_from_prefix(prefix: Path) -> str:
    """~/.wine -> "main"; ~/.wine-brokerB -> "brokerB" (o sufixo é o id)."""
    name = prefix.name.lstrip(".")
    if name == "wine":
        return "main"
    return name[5:] if name.startswith("wine-") else name


def _who_exports(files_dir: Path) -> dict:
    """Lê o account_state.json do terminal: quem ele está exportando, e quando."""
    path = files_dir / "account_state.json"
    try:
        age = time.time() - path.stat().st_mtime
        acc = (json.loads(path.read_text(encoding="utf-8", errors="replace")).get("account") or {})
    except (OSError, json.JSONDecodeError):
        return {"login": None, "server": "", "age_s": None}
    return {"login": acc.get("login"), "server": str(acc.get("server") or ""),
            "age_s": round(age, 1)}


def discover(home: Path | None = None, extras: list[str] | None = None) -> list[dict]:
    """Prefixos Wine com um MT5 instalado dentro (ordenados por id)."""
    home = home or Path.home()
    seen, out = set(), []
    for prefix in sorted(home.glob(".wine*")) + [Path(e).expanduser() for e in (extras or [])]:
        prefix = prefix.resolve()
        if prefix in seen or not (prefix / MT5_REL).is_dir():
            continue
        seen.add(prefix)
        files_dir = prefix / APP_STATE_REL
        info = _who_exports(files_dir)
        acc_id = _id_from_prefix(prefix)
        label = (f"{info['server']} - {info['login']}"
                 if info["login"] else f"Conta {acc_id}")
        out.append({"id": acc_id, "label": label, "files_dir": str(files_dir),
                    "exporta": files_dir.is_dir(), **info})
    return out


def dir_do_papel(acc: dict, papel: str) -> str:
    """Pasta de um PAPEL numa entrada do accounts.json (espelha config.Account)."""
    if papel == "data":
        return str(acc.get("data_dir") or acc.get("files_dir") or "")
    return str(acc.get("trade_dir") or acc.get("files_dir") or "")


def resolve_dir(valor: str, home: Path | None = None, papel: str = "data",
                arquivo: Path | None = None) -> str | None:
    """Caminho do app_state a partir de: pasta, prefixo Wine, id de conta JÁ
    registrada no accounts.json, ou id de terminal do --discover.

    O id de conta registrada vem antes do --discover de propósito: somar um
    terminal de execução ao que já existe é dizer "os dados continuam vindo da
    conta `main`", e quem sabe onde `main` lê é o accounts.json — o --discover
    só enxerga prefixo Wine no lugar padrão (numa VPS, ou com o prefixo em
    outro disco, ele não acha e a conta nasceria sem o terminal de dados).
    `papel` decide de qual das duas pastas dela estamos falando.
    """
    p = Path(valor).expanduser()
    if (p / MT5_REL).is_dir():          # passaram o prefixo Wine
        return str(p / APP_STATE_REL)
    if p.is_dir():                      # passaram a pasta app_state direto
        return str(p)
    try:                                # passaram o id de uma conta do app
        for a in load(arquivo or DEFAULT_FILE):
            achado = dir_do_papel(a, papel)
            if a.get("id") == valor and achado:
                return achado
    except (OSError, json.JSONDecodeError, ValueError):
        pass                            # arquivo ruim: quem reclama é o main()
    for f in discover(home):            # passaram o id de um terminal descoberto
        if f["id"] == valor:
            return f["files_dir"]
    return None


def _print_found(found: list[dict]) -> None:
    if not found:
        print("nenhum terminal MT5 achado em ~/.wine* — passe o caminho do prefixo como argumento")
        return
    print(f"{len(found)} terminal(is) MT5 encontrado(s):\n")
    for f in found:
        if f["login"]:
            quem = f"{f['label']}  (exportou há {f['age_s']:.0f}s)"
        elif f["exporta"]:
            quem = "pasta app_state existe, mas sem account_state.json — falta o serviço AccountExport"
        else:
            quem = "ainda não exportou nada — falta anexar os _EXP/AccountExport"
        print(f"  id={f['id']:<12} {quem}\n      {f['files_dir']}")


def _explica_arquivo_ruim(path: Path, erro: Exception) -> None:
    """Erro de formato só ajuda se disser o que ELE achou no arquivo."""
    print(f"add_account: não consegui ler {path}\n"
          f"             {erro}", file=sys.stderr)
    try:
        bruto = path.read_text(encoding="utf-8").strip()
        topo = json.loads(bruto)
        if isinstance(topo, dict):
            print(f"             topo do arquivo: objeto com as chaves "
                  f"{', '.join(list(topo)[:6]) or '(nenhuma)'}", file=sys.stderr)
        print(f"             começa com: {bruto[:120]}", file=sys.stderr)
    except (OSError, json.JSONDecodeError):
        pass                              # JSON quebrado: o erro acima já diz
    print('             esperado: [ {"id": ..., "label": ..., "files_dir": ...}, ... ]\n'
          "             (nada foi gravado — o arquivo está intacto)", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="acrescenta uma conta no accounts.json")
    p.add_argument("id", nargs="?")
    p.add_argument("label", nargs="?")
    p.add_argument("files_dir", nargs="?")
    p.add_argument("--force", action="store_true", help="atualiza se o id já existir")
    p.add_argument("--file", type=Path, default=DEFAULT_FILE)
    p.add_argument("--discover", action="store_true",
                   help="procura terminais MT5 nos prefixos Wine da máquina")
    p.add_argument("--write", action="store_true",
                   help="com --discover: registra o que achou no accounts.json")
    p.add_argument("--data-dir", help="terminal dos INDICADORES (caminho, prefixo Wine ou id do --discover)")
    p.add_argument("--trade-dir", help="terminal da CONTA e das ORDENS (idem)")
    p.add_argument("--home", type=Path, default=None, help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    if args.discover:
        extras = [a for a in (args.id, args.label, args.files_dir) if a]
        found = discover(args.home, extras)
        _print_found(found)
        if not args.write:
            if found:
                print("\n(nada gravado — repita com --write pra registrar no accounts.json)")
            return 0
        try:
            accounts = load(args.file)
        except (json.JSONDecodeError, ValueError) as e:
            _explica_arquivo_ruim(args.file, e)
            return 1
        print()
        for f in found:
            try:
                accounts, acao = merge(accounts, f["id"], f["label"],
                                      {"files_dir": f["files_dir"]}, args.force)
                print(f"  {f['id']}: {acao}")
            except KeyError:
                print(f"  {f['id']}: já existe — mantida como está (--force sobrescreve)")
        save(args.file, accounts)
        print(f"\naccounts.json: {len(accounts)} conta(s) em {args.file}")
        return 0

    if not (args.id and args.label):
        p.error("informe id e label (ou use --discover)")
    if bool(args.data_dir) != bool(args.trade_dir):
        p.error("--data-dir e --trade-dir andam JUNTOS: sem os dois, a conta fica "
                "sem um dos papéis (indicadores ou ordens)")
    if args.data_dir:
        dirs = {}
        for chave, valor in (("data_dir", args.data_dir), ("trade_dir", args.trade_dir)):
            papel = "data" if chave == "data_dir" else "trade"
            achado = resolve_dir(valor, args.home, papel, args.file)
            if achado is None:
                print(f"add_account: não achei o terminal '{valor}' — passe o caminho da pasta "
                      "app_state, o prefixo Wine, o id de uma conta do accounts.json, "
                      "ou um id do --discover", file=sys.stderr)
                return 1
            dirs[chave] = achado
        if dirs["data_dir"] == dirs["trade_dir"]:
            print("add_account: data e trade apontam pro MESMO terminal — use o formato "
                  "de terminal único (id label files_dir)", file=sys.stderr)
            return 1
    elif args.files_dir:
        dirs = {"files_dir": args.files_dir}
    else:
        p.error("informe files_dir, ou --data-dir + --trade-dir")

    try:
        accounts = load(args.file)
    except (json.JSONDecodeError, ValueError) as e:
        _explica_arquivo_ruim(args.file, e)
        return 1
    try:
        novo, acao = merge(accounts, args.id, args.label, dirs, args.force)
    except KeyError:
        print(f"add_account: a conta '{args.id}' já existe em {args.file}\n"
              "             use --force pra atualizar (os demais campos são preservados)",
              file=sys.stderr)
        return 2
    save(args.file, novo)
    onde = ("dados + execução em terminais separados" if "data_dir" in dirs
            else "um terminal pros dois papéis")
    print(f"add_account: conta '{args.id}' {acao} — {onde} ({len(novo)} no total)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
