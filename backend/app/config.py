"""Configuração do backend — lida do .env na pasta backend/."""
import json
import sys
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


settings = Settings()


# ---- multi-conta ----
# Uma conta do app = os terminais MT5 de onde ela lê. Configurar em
# backend/accounts.json (ver accounts.example.json). Sem o arquivo, cai numa
# conta única a partir de MT5_FILES_DIR (retrocompatível).
#
# Os dois papéis podem morar em terminais DIFERENTES (§3b do setup):
#   data_dir  = quem exporta css/ifm/atr — vale usar o broker com mais histórico
#   trade_dir = quem exporta a conta (account_state.json) e recebe as ordens
#               (app_cmd/) — é a corretora onde o dinheiro está de fato
# `files_dir` sozinho = um terminal só fazendo os dois papéis (o caso simples).
class Account(BaseModel):
    id: str
    label: str
    files_dir: str = ""
    data_dir: str = ""
    trade_dir: str = ""

    @property
    def data(self) -> str:
        """Pasta app_state dos INDICADORES (css/ifm/atr)."""
        return self.data_dir or self.files_dir

    @property
    def trade(self) -> str:
        """Pasta app_state da CONTA e das ORDENS (account_state.json, app_cmd/)."""
        return self.trade_dir or self.files_dir

    @property
    def split(self) -> bool:
        """True quando os dados vêm de um terminal e as ordens vão pra outro."""
        return bool(self.data and self.trade and self.data != self.trade)


_ACCOUNTS_FILE = Path(__file__).resolve().parent.parent / "accounts.json"


def normalize_accounts(data: object) -> list[dict]:
    """Formas aceitas do accounts.json -> lista de contas.

    Espelha `normalize()` do `deploy/add_account.py` (os dois têm que aceitar
    o mesmo conjunto — `test_accounts_format` compara). Escrever o arquivo à
    mão convida às variações; nenhuma delas é ambígua.
    """
    if isinstance(data, list):
        if all(isinstance(a, dict) for a in data):
            return data
        raise ValueError("a lista tem item que não é objeto {…}")
    if isinstance(data, dict):
        if isinstance(data.get("accounts"), list):
            return normalize_accounts(data["accounts"])
        if "id" in data:
            return [data]
        if data and all(isinstance(v, dict) for v in data.values()):
            return [{"id": k, **v} for k, v in data.items()]
    tipo = {list: "lista", dict: "objeto"}.get(type(data), type(data).__name__)
    raise ValueError(f"esperava uma lista de contas, veio {tipo}")


_avisado: set[str] = set()


def _avisa(msg: str) -> None:
    """Reclama UMA vez por mensagem (get_accounts roda a cada request)."""
    if msg not in _avisado:
        _avisado.add(msg)
        print(f"fm-app: {msg}", file=sys.stderr, flush=True)


def get_accounts() -> list[Account]:
    if settings.mock:
        return [Account(id="demo", label="Demo A", files_dir=""),
                Account(id="demo2", label="Demo B", files_dir="")]
    try:
        raw = _ACCOUNTS_FILE.read_text(encoding="utf-8")
    except OSError:
        return [Account(id="main", label="Principal", files_dir=settings.mt5_files_dir)]
    try:
        accs = [Account(**a) for a in normalize_accounts(json.loads(raw))]
    except (json.JSONDecodeError, TypeError, ValueError, KeyError) as e:
        # antes isso caía calado na conta única do MT5_FILES_DIR: o app abria
        # "funcionando" com a conta errada e nada dizia por quê
        _avisa(f"{_ACCOUNTS_FILE} ilegível ({e}) — usando a conta única de MT5_FILES_DIR")
        accs = []
    if accs:
        return accs
    return [Account(id="main", label="Principal", files_dir=settings.mt5_files_dir)]


def resolve_account(account_id: str | None) -> Account | None:
    accs = get_accounts()
    if not accs:
        return None
    if account_id is None:
        return accs[0]
    return next((a for a in accs if a.id == account_id), None)
