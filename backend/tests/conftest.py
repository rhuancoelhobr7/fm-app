"""Garante que `app` seja importável rodando pytest de qualquer diretório."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest                                   # noqa: E402  (depois do sys.path)
from pydantic_core import PydanticUndefined     # noqa: E402

from app import config                          # noqa: E402


@pytest.fixture(autouse=True)
def _sem_accounts_json(tmp_path, monkeypatch):
    """A suíte não pode depender do `backend/accounts.json` da máquina.

    Em produção esse arquivo existe (e o `deploy/mt5-add-account.sh` cria), com
    as contas reais do usuário — e aí tudo que assume a conta única "main" de
    `MT5_FILES_DIR` quebra: rodar os testes no PC do usuário falhava em 13
    casos. Cada teste começa como se o arquivo não existisse; quem precisa de
    um específico aponta o `_ACCOUNTS_FILE` na hora.
    """
    monkeypatch.setattr(config, "_ACCOUNTS_FILE", tmp_path / "accounts-que-nao-existe.json")


@pytest.fixture(autouse=True)
def _sem_env(monkeypatch):
    """A suíte também não pode depender do `backend/.env` da máquina.

    O README manda criar um `.env` com `MOCK=1` para desenvolver — e aí a
    suíte inteira rodava em modo mock sem pedir, quebrando 16 casos que
    esperam o caminho real. Cada teste começa nos defaults do `Settings`;
    quem precisa de mock (ou de token) liga por monkeypatch, como já faz.
    """
    for nome, campo in type(config.settings).model_fields.items():
        if campo.default is not PydanticUndefined:
            monkeypatch.setattr(config.settings, nome, campo.default, raising=False)
