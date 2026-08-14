"""Configuração do backend — lida do .env na pasta backend/."""
import json
import os
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Pasta MQL5/Files/app_state do terminal MT5 (ver docs/setup.md p/ achar)
    mt5_files_dir: str = ""

    # Token exigido em /api/* e /ws (?token= ou header X-Token)
    api_token: str = "troque-este-token"

    host: str = "0.0.0.0"
    port: int = 8420

    # true = serve dados de exemplo de backend/mock/ (dev sem MT5, qualquer SO)
    mock: bool = False

    # Idade máxima (s) antes de marcar cada fonte como "stale"
    stale_css: int = 30
    stale_ifm: int = 240
    stale_atr: int = 30
    # Idade máxima do account_state.json (serviço AccountExport) p/ "connected"
    stale_account: int = 30

    # ---- fase 3 (execução) — ver regra 3 do CLAUDE.md ----
    # Execução real desligada por padrão; ligar com EXEC_ENABLED=1 no .env
    exec_enabled: bool = False
    # Teto de risco% por cesta (o EA também clampa do lado dele)
    max_risk_pct: float = 2.0
    # Exposição: recusa executar se já houver mais que isto de posições na moeda
    max_open_pairs_per_ccy: int = 2

    # ---- troca de conta DENTRO do terminal (relogin; ver mt5_switch.py) ----
    # 0 desliga o botão de trocar conta sem mexer no accounts.json.
    switch_enabled: bool = True
    # Quanto esperar o AccountExport reportar o login novo depois do restart
    # (o terminal sobe rápido; o que demora é reconectar e reaquecer).
    switch_timeout_s: int = 240

    # Caminho RÁPIDO: logar no terminal que já está rodando (o diálogo de login
    # do MT5, via xdotool) em vez de reiniciar — sem reaquecer indicador nenhum.
    # É automação de janela: se falhar, cai sozinho no restart. 0 desliga.
    switch_ui: bool = True
    # Nome da janela do terminal (busca por classe `terminal64.exe` vem antes)
    switch_ui_window: str = "MetaTrader 5"
    # Roteiro de teclas até o login entrar — ver docs/setup.md §3c.
    #   key:<tecla>  tecla/atalho xdotool    type:<txt>  digita ({login}/{server})
    #   pass         digita a senha (stdin, nunca em linha de comando)
    #   sleep:<ms>   pausa
    switch_ui_seq: str = ("key:alt+f sleep:400 key:l sleep:900 type:{login} key:Tab "
                          "pass key:Tab type:{server} sleep:300 key:Return")
    # Quanto esperar a confirmação do login pela UI antes de cair pro restart
    switch_ui_timeout_s: int = 60


settings = Settings()

_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def env_value(key: str) -> str:
    """Lê uma chave CRUA do ambiente ou do backend/.env.

    O pydantic-settings só mapeia os campos declarados em `Settings`; as senhas
    de conta são dinâmicas (uma por conta, nome escolhido no accounts.json),
    então precisam desta leitura direta. Nada disso vai pro git: `.env` está
    no `.gitignore` (regra 4 do CLAUDE.md).
    """
    if not key:
        return ""
    val = os.environ.get(key)
    if val:
        return val
    try:
        for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


# ---- multi-conta ----
# Cada conta = um terminal MT5 (broker próprio) exportando pra sua pasta.
# Configurar em backend/accounts.json (ver accounts.example.json). Se o arquivo
# não existir, cai numa conta única a partir de MT5_FILES_DIR (retrocompatível).
class Account(BaseModel):
    id: str
    label: str
    files_dir: str = ""

    # ---- relogin no MESMO terminal (opcional; ver docs/setup.md §3c) ----
    # Contas que compartilham o mesmo `wine_prefix` (e portanto o mesmo
    # files_dir) são o MESMO terminal MT5: alternar entre elas derruba e sobe
    # o terminal com outro login (mt5_switch.py). Contas com prefixos
    # diferentes seguem sendo terminais paralelos — a troca é instantânea.
    wine_prefix: str = ""          # ex.: /home/rhuan/.wine
    terminal_exe: str = ""         # default: <prefix>/drive_c/Program Files/MetaTrader 5/terminal64.exe
    login: int | None = None       # número da conta na corretora
    server: str = ""               # nome do servidor (igual ao do MT5)
    password_env: str = ""         # nome da variável (ambiente ou .env) com a senha
    password: str = ""             # alternativa direta (accounts.json é gitignored)

    def secret(self) -> str:
        """Senha da conta: `password_env` (preferido) ou `password` literal."""
        return env_value(self.password_env) if self.password_env else self.password


_ACCOUNTS_FILE = Path(__file__).resolve().parent.parent / "accounts.json"

# Contas de mock: `demo` e `demo2` são terminais SEPARADOS (troca instantânea,
# como sempre foi) e `demo3` divide o terminal com `demo` — é ela que exercita
# o botão de relogin sem precisar de MT5 nenhum (mt5_switch finge o restart).
_MOCK_A, _MOCK_B = "/mock/wine-a", "/mock/wine-b"


def get_accounts() -> list[Account]:
    if settings.mock:
        return [Account(id="demo", label="Demo A", files_dir="", wine_prefix=_MOCK_A,
                        login=12345678, server="BrokerA-Demo", password="x"),
                Account(id="demo2", label="Demo B", files_dir="", wine_prefix=_MOCK_B,
                        login=22222222, server="BrokerB-Demo", password="x"),
                Account(id="demo3", label="Demo A2 (mesmo terminal)", files_dir="",
                        wine_prefix=_MOCK_A, login=33333333, server="BrokerA-Demo",
                        password="x")]
    try:
        raw = json.loads(_ACCOUNTS_FILE.read_text(encoding="utf-8"))
        accs = [Account(**a) for a in raw]
        if accs:
            return accs
    except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError):
        pass
    return [Account(id="main", label="Principal", files_dir=settings.mt5_files_dir)]


def resolve_account(account_id: str | None) -> Account | None:
    accs = get_accounts()
    if not accs:
        return None
    if account_id is None:
        return accs[0]
    return next((a for a in accs if a.id == account_id), None)
