"""Troca de conta DENTRO do terminal MT5 (relogin), acionada por um botão no app.

Por que é assim: um terminal MT5 fica logado em UMA conta e não existe API de
login — nem em MQL5 (só `AccountInfo*`, leitura), nem pela lib Python (que é
só-Windows e, mesmo lá, religaria a conexão dela, não o terminal que roda os
exporters). Então "trocar de conta" aqui é, literalmente:

    wineserver -k  (derruba o terminal daquele prefixo Wine)
    escreve um .ini de startup com Login/Password/Server (0600, temporário)
    deploy/mt5-launch.sh <prefix>  com FM_MT5_CONFIG -> terminal64.exe /config:

É caro: ao voltar, os indicadores reaquecem do zero (SE_Preload dos 28 pares),
então o app fica minutos "DESATUALIZADO". Por isso a troca nunca é automática —
é um botão com confirmação, e o andamento aparece na tela.

Contas que dividem o mesmo `wine_prefix` são o mesmo terminal (é aí que o botão
aparece). Contas em prefixos diferentes continuam sendo terminais paralelos,
com troca instantânea — ver docs/setup.md §3b (paralelo) e §3c (relogin).

Limites: só Linux/Wine (é como o MT5 roda neste projeto). Nada aqui calcula
indicador nem escreve em `app_state/` — as regras 1 e 5 do CLAUDE.md seguem
valendo; o que é novo é o backend gerenciar o PROCESSO do terminal.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from .config import Account, settings

_LAUNCH_SH = Path(__file__).resolve().parent.parent.parent / "deploy" / "mt5-launch.sh"
_CONFIG_BASENAME = "fm_login.ini"     # vai em <prefix>/drive_c/ => C:\fm_login.ini
_POLL_S = 2.0
_GRACE_S = 25.0            # espera o terminal fechar sozinho antes de forçar
_KILL_TIMEOUT_S = 45.0
_MOCK_STEP_S = 2.0

# Estados do job. Terminais em "ok"/"erro"/"timeout" podem receber outra troca.
DONE = ("ok", "erro", "timeout")

# Um job por terminal (chave = wine_prefix). Em memória de propósito: reiniciar
# o backend perde o ACOMPANHAMENTO, não a troca — quem manda é o login que o
# AccountExport reporta no account_state.json.
_jobs: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()

# mock: qual login cada "terminal" fingido está rodando (default = a 1ª conta
# daquele prefixo), por prefixo — o mock tem dois terminais.
_mock_login: dict[str, int | None] = {}


# ---------------- helpers ----------------

def terminal_id(acc: Account) -> str:
    """Id opaco do terminal — agrupa contas que dividem prefixo sem expor o caminho."""
    if not acc.wine_prefix:
        return ""
    return hashlib.sha1(acc.wine_prefix.encode("utf-8")).hexdigest()[:8]


def _exe(acc: Account) -> str:
    if acc.terminal_exe:
        return acc.terminal_exe
    return str(Path(acc.wine_prefix) / "drive_c" / "Program Files" / "MetaTrader 5" / "terminal64.exe")


def _mock_logged(acc: Account) -> int | None:
    key = acc.wine_prefix
    if key not in _mock_login:
        from .config import get_accounts
        first = next((a for a in get_accounts() if a.wine_prefix == key), None)
        _mock_login[key] = first.login if first else None
    return _mock_login[key]


def why_not(acc: Account | None) -> str | None:
    """Motivo de esta conta NÃO poder trocar o login do terminal (None = pode)."""
    if acc is None:
        return "conta desconhecida"
    if not settings.switch_enabled:
        return "troca de conta desligada (SWITCH_ENABLED=0 no .env)"
    if not acc.wine_prefix:
        return "conta sem wine_prefix no accounts.json"
    if acc.login is None or not acc.server:
        return "conta sem login/server no accounts.json"
    if not acc.secret():
        return "senha não configurada (password_env/password no accounts.json)"
    if settings.mock:
        return None
    if not acc.files_dir:
        return "conta sem files_dir — sem ele não dá pra confirmar o login novo"
    if os.name != "posix":
        return "relogin só é suportado no Linux/Wine"
    if not Path(acc.wine_prefix).is_dir():
        return f"prefixo Wine não existe: {acc.wine_prefix}"
    if not Path(_exe(acc)).is_file():
        return f"terminal64.exe não encontrado: {_exe(acc)}"
    if not _LAUNCH_SH.is_file():
        return f"script de start não encontrado: {_LAUNCH_SH}"
    return None


def logged_state(acc: Account | None) -> dict[str, Any]:
    """Quem está logado NO TERMINAL agora (do account_state.json, cru)."""
    empty = {"login": None, "server": "", "positions": 0, "age_s": None}
    if acc is None:
        return empty
    if settings.mock:
        return {"login": _mock_logged(acc), "server": acc.server, "positions": 0, "age_s": 0.0}
    if not acc.files_dir:
        return empty
    path = Path(acc.files_dir) / "account_state.json"
    try:
        age = time.time() - path.stat().st_mtime
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return empty
    a = data.get("account") or {}
    try:
        login = int(a.get("login"))
    except (TypeError, ValueError):
        login = None
    return {"login": login, "server": str(a.get("server") or ""),
            "positions": len(data.get("positions") or []), "age_s": round(age, 1)}


def account_guard(acc: Account | None, out: dict[str, Any]) -> dict[str, Any]:
    """Terminal compartilhado: o `account_state.json` é de QUEM está logado.

    Se o arquivo é de outra conta (troca pendente, ou ainda em andamento), não
    dá pra mostrar equity/posições do vizinho como se fossem desta conta —
    derruba pra offline e sinaliza `other_login` pro app explicar a situação.
    Conta sem `login` no accounts.json não é afetada (retrocompatível).
    """
    if acc is None or acc.login is None:
        return out
    cur = _mock_logged(acc) if settings.mock else (out.get("account") or {}).get("login")
    try:
        cur = int(cur)
    except (TypeError, ValueError):
        return out
    if cur == int(acc.login):
        return out
    return {**out, "connected": False, "account": None, "positions": [],
            "closed_today": [], "other_login": cur}


# ---------------- status ----------------

def _job_of(acc: Account) -> dict[str, Any] | None:
    with _lock:
        job = _jobs.get(acc.wine_prefix)
        return dict(job, elapsed_s=round(time.time() - job["started_at"], 1)) if job else None


def _set(key: str, state: str, error: str | None = None, **extra: Any) -> None:
    with _lock:
        job = _jobs.get(key)
        if job is not None:
            job["state"], job["error"] = state, error
            job.update(extra)


def status(acc: Account | None) -> dict[str, Any]:
    reason = why_not(acc)
    logged = logged_state(acc)
    ready = False
    if acc is not None and acc.login is not None and logged["login"] == acc.login:
        # arquivo velho = terminal fechado: "pronto" só se o export está vivo
        ready = logged["age_s"] is not None and logged["age_s"] <= settings.stale_account
    return {
        "supported": reason is None,
        "reason": reason,
        "account_id": acc.id if acc else None,
        "label": acc.label if acc else None,
        "target_login": acc.login if acc else None,
        "target_server": acc.server if acc else "",
        "terminal": terminal_id(acc) if acc else "",
        "logged": logged,
        "ready": ready,
        "timeout_s": settings.switch_timeout_s,
        "ui_timeout_s": settings.switch_ui_timeout_s if settings.switch_ui else 0,
        "job": _job_of(acc) if acc and acc.wine_prefix else None,
    }


# ---------------- a troca ----------------

def switch(acc: Account | None) -> dict[str, Any]:
    """Dispara o relogin em background e volta na hora (o app acompanha por status)."""
    reason = why_not(acc)
    if reason or acc is None:
        return {"ok": False, "error": reason or "conta desconhecida", **status(acc)}
    key = acc.wine_prefix
    with _lock:
        job = _jobs.get(key)
        busy = bool(job and job["state"] not in DONE)
        if not busy:
            _jobs[key] = {"state": "parando", "account_id": acc.id, "target_login": acc.login,
                          "started_at": time.time(), "error": None}
    # status() pega o mesmo lock — só depois de soltar (threading.Lock não reentra)
    if busy:
        return {"ok": False, "error": "já existe uma troca em andamento neste terminal",
                **status(acc)}
    threading.Thread(target=_run, args=(acc,), name=f"mt5-switch-{acc.id}", daemon=True).start()
    return {"ok": True, **status(acc)}


def _run(acc: Account) -> None:
    key, cfg = acc.wine_prefix, None
    try:
        if settings.mock:
            _run_mock(acc)
            return
        # 1ª tentativa: logar no terminal de pé (segundos, sem reaquecer nada).
        # Só cai pro restart se o login novo não confirmar — a UI do MT5 muda
        # com idioma/versão, então o caro continua existindo como rede.
        _set(key, "logando", path="ui")
        if _ui_login(acc):
            _set(key, "ok", path="ui")
            return
        _set(key, "parando", path="restart")
        _kill_terminal(acc)
        cfg = _write_login_ini(acc)
        _set(key, "subindo")
        _launch(acc)
        _set(key, "reaquecendo")
        if _await_login(acc):
            _set(key, "ok")
        else:
            _set(key, "timeout",
                 f"o terminal subiu mas o AccountExport não reportou o login {acc.login} "
                 f"em {settings.switch_timeout_s}s — confira senha/servidor no accounts.json "
                 "e se o serviço AccountExport está anexado")
    except Exception as e:                      # noqa: BLE001 — vira mensagem na tela
        _set(key, "erro", str(e))
    finally:
        if cfg is not None:
            try:
                cfg.unlink()                    # a senha não fica no disco do prefixo
            except OSError:
                pass


# ---------------- caminho rápido: logar no terminal que já está de pé ----------------

def _display_env(acc: Account) -> dict[str, str]:
    env = {**os.environ, "WINEPREFIX": acc.wine_prefix}
    if not env.get("DISPLAY") and env.get("FM_DISPLAY"):
        env["DISPLAY"] = env["FM_DISPLAY"]     # VPS headless: o Xvfb do fm-xvfb.service
    return env


def _xdo(env: dict[str, str], args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["xdotool"] + args, env=env, timeout=20, check=False,
                          input=stdin, capture_output=True, text=True)


def _prefix_of_pid(pid: str) -> str:
    """WINEPREFIX do processo (do /proc) — sem isso não dá pra saber QUAL terminal é."""
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""
    for item in raw.split("\0"):
        if item.startswith("WINEPREFIX="):
            return item[len("WINEPREFIX="):].rstrip("/")
    return os.path.expanduser("~/.wine")       # sem a var, o Wine usa o prefixo padrão


def _find_window(acc: Account, env: dict[str, str]) -> str | None:
    """Janela do terminal DESTE prefixo.

    Com vários terminais no mesmo display (a VPS roda todos num Xvfb só), a
    busca por nome/classe casa com todos — e digitar a senha na janela errada
    seria uma tentativa de login na conta errada. Por isso cada candidata é
    conferida pelo WINEPREFIX do processo dono.
    """
    want = acc.wine_prefix.rstrip("/")
    seen: list[str] = []
    for args in (["search", "--class", "terminal64.exe"],
                 ["search", "--name", settings.switch_ui_window]):
        try:
            out = _xdo(env, args)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        seen += [w.strip() for w in out.stdout.splitlines() if w.strip()]
    for win in seen:
        try:
            pid = _xdo(env, ["getwindowpid", win]).stdout.strip()
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        if pid and _prefix_of_pid(pid) == want:
            return win
    return None


def _ui_steps(acc: Account) -> list[tuple[str, str]]:
    """Roteiro do .env -> [(verbo, argumento)] (a senha nunca entra aqui)."""
    steps = []
    for tok in settings.switch_ui_seq.split():
        verb, _, arg = tok.partition(":")
        arg = arg.replace("{login}", str(acc.login)).replace("{server}", acc.server)
        steps.append((verb, arg))
    return steps


def _ui_login(acc: Account) -> bool:
    """Tenta trocar a conta SEM reiniciar (diálogo de login do terminal).

    O ganho é todo o reaquecimento: gráficos, histórico e indicadores continuam
    carregados, só a conexão troca. Em compensação é automação de UI — depende
    do idioma/versão do MT5 —, então aqui nada é "melhor esforço": ou o
    AccountExport confirma o login novo dentro do prazo, ou isto devolve False
    e quem resolve é o restart.
    """
    if not settings.switch_ui or shutil.which("xdotool") is None:
        return False
    env = _display_env(acc)
    if not env.get("DISPLAY"):
        return False
    win = _find_window(acc, env)
    if win is None:
        return False
    # as teclas vão por XTEST (sem --window): app Wine ignora evento sintético
    # entregue direto na janela. Em troca, elas seguem o FOCO — por isso a
    # janela é reativada antes de digitar, e de novo antes da senha.
    try:
        if _xdo(env, ["windowactivate", "--sync", win]).returncode != 0:
            return False
        for verb, arg in _ui_steps(acc):
            if verb == "key":
                _xdo(env, ["key", "--clearmodifiers", arg])
            elif verb == "type":
                _xdo(env, ["type", "--clearmodifiers", "--delay", "40", "--", arg])
            elif verb == "pass":
                _xdo(env, ["windowactivate", "--sync", win])
                # --file - lê da entrada padrão: a senha não passa por argv
                # (ficaria visível num `ps` de qualquer usuário da máquina)
                _xdo(env, ["type", "--clearmodifiers", "--delay", "40", "--file", "-"],
                     stdin=acc.secret())
            elif verb == "sleep":
                time.sleep(min(float(arg or 0), 5000) / 1000.0)
    except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
        return False
    return _await_login(acc, timeout=settings.switch_ui_timeout_s)


def _wait_prefix(env: dict[str, str], timeout: float) -> bool:
    """Espera todo processo do prefixo sair (wineserver -w). False = não saiu."""
    try:
        subprocess.run(["wineserver", "-w"], env=env, timeout=timeout, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except FileNotFoundError:
        raise RuntimeError("wineserver não encontrado no PATH (Wine instalado?)") from None
    except subprocess.TimeoutExpired:
        return False


def _kill_terminal(acc: Account) -> None:
    """Fecha o terminal do prefixo — com educação primeiro.

    `taskkill` (sem /F) manda WM_CLOSE: o MT5 fecha gravando os caches de
    timeseries. Isso importa pro tempo de volta — terminal morto no SIGKILL
    revalida (e às vezes rebaixa) o histórico dos 28 pares no start seguinte,
    que é justamente a parte cara do reaquecimento. Só se ele não sair no
    prazo é que vai no braço (wineserver -k).
    """
    env = {**os.environ, "WINEPREFIX": acc.wine_prefix}
    try:
        subprocess.run(["wine", "taskkill", "/IM", Path(_exe(acc)).name], env=env,
                       timeout=_GRACE_S, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass                                  # sem wine no PATH ou travou: o -k resolve
    if _wait_prefix(env, _GRACE_S):
        return
    try:
        subprocess.run(["wineserver", "-k"], env=env, timeout=_KILL_TIMEOUT_S, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        raise RuntimeError("wineserver não encontrado no PATH (Wine instalado?)") from None
    except subprocess.TimeoutExpired:
        pass
    if not _wait_prefix(env, _KILL_TIMEOUT_S):
        raise RuntimeError(
            f"o terminal não fechou em {int(_GRACE_S + _KILL_TIMEOUT_S)}s — "
            "feche na mão e tente de novo")


def _write_login_ini(acc: Account) -> Path:
    """.ini de startup do MT5 (C:\\fm_login.ini), criado já com permissão 0600."""
    path = Path(acc.wine_prefix) / "drive_c" / _CONFIG_BASENAME
    body = ("; FM App - arquivo TEMPORARIO de login (apagado assim que o MT5 conecta)\n"
            "[Common]\n"
            f"Login={acc.login}\n"
            f"Password={acc.secret()}\n"
            f"Server={acc.server}\n")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(body)
    return path


def _launch(acc: Account) -> None:
    """Sobe o terminal pelo mesmo script do auto-start, com /config: do login.

    `start_new_session` desgruda o processo do backend: reiniciar o serviço do
    app (ou o auto-deploy) não derruba o MT5 junto.
    """
    env = {**os.environ, "WINEPREFIX": acc.wine_prefix,
           "FM_MT5_CONFIG": f"C:\\{_CONFIG_BASENAME}"}
    subprocess.Popen(["/bin/sh", str(_LAUNCH_SH), acc.wine_prefix, _exe(acc)],
                     env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def _await_login(acc: Account, timeout: float | None = None) -> bool:
    """Espera o AccountExport reportar o login-alvo, fresco."""
    deadline = time.time() + (settings.switch_timeout_s if timeout is None else timeout)
    while time.time() < deadline:
        st = logged_state(acc)
        if st["login"] == acc.login and st["age_s"] is not None and st["age_s"] <= settings.stale_account:
            return True
        time.sleep(_POLL_S)
    return False


def _run_mock(acc: Account) -> None:
    """MOCK=1: finge o restart (pra dar pra mexer no botão sem MT5 nenhum)."""
    for state in ("logando", "parando", "subindo", "reaquecendo"):
        _set(acc.wine_prefix, state)
        time.sleep(_MOCK_STEP_S)
    _mock_login[acc.wine_prefix] = acc.login
    _set(acc.wine_prefix, "ok")
