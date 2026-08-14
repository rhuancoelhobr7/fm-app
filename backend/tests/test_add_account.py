"""deploy/add_account.py — mexe no arquivo que guarda as senhas das contas."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "add_account", Path(__file__).resolve().parent.parent.parent / "deploy" / "add_account.py")
add_account = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(add_account)


@pytest.fixture()
def arquivo(tmp_path):
    p = tmp_path / "accounts.json"
    p.write_text(json.dumps([
        {"id": "main", "label": "Broker A", "files_dir": "/a/app_state",
         "wine_prefix": "/home/u/.wine", "login": 111, "password": "s3nha"},
    ]), encoding="utf-8")
    return p


def _run(arquivo, *args):
    return add_account.main([*args, "--file", str(arquivo)])


def test_acrescenta_preservando_as_existentes(arquivo):
    assert _run(arquivo, "b", "Broker B", "/b/app_state") == 0
    accs = json.loads(arquivo.read_text(encoding="utf-8"))
    assert [a["id"] for a in accs] == ["main", "b"]
    assert accs[0]["password"] == "s3nha"        # a conta antiga não foi tocada
    assert accs[1] == {"id": "b", "label": "Broker B", "files_dir": "/b/app_state"}


def test_id_repetido_nao_sobrescreve_sem_force(arquivo):
    antes = arquivo.read_text(encoding="utf-8")
    assert _run(arquivo, "main", "Outro Nome", "/x/app_state") == 2
    assert arquivo.read_text(encoding="utf-8") == antes


def test_force_atualiza_mas_mantem_a_senha(arquivo):
    assert _run(arquivo, "main", "Broker A (novo)", "/novo/app_state", "--force") == 0
    a = json.loads(arquivo.read_text(encoding="utf-8"))[0]
    assert a["label"] == "Broker A (novo)" and a["files_dir"] == "/novo/app_state"
    assert a["password"] == "s3nha" and a["login"] == 111 and a["wine_prefix"] == "/home/u/.wine"


def test_backup_e_permissao_fechada(arquivo):
    _run(arquivo, "b", "Broker B", "/b/app_state")
    bak = arquivo.with_suffix(".json.bak")
    assert json.loads(bak.read_text(encoding="utf-8"))[0]["id"] == "main"
    assert (arquivo.stat().st_mode & 0o777) == 0o600
    assert (bak.stat().st_mode & 0o777) == 0o600


def test_arquivo_ausente_ou_vazio_vira_lista(tmp_path):
    novo = tmp_path / "accounts.json"
    assert _run(novo, "a", "Conta A", "/a") == 0
    assert [x["id"] for x in json.loads(novo.read_text(encoding="utf-8"))] == ["a"]
    vazio = tmp_path / "vazio.json"
    vazio.write_text("  \n", encoding="utf-8")
    assert _run(vazio, "a", "Conta A", "/a") == 0


def test_json_quebrado_nao_e_apagado(tmp_path):
    ruim = tmp_path / "accounts.json"
    ruim.write_text('[{"id": "main",', encoding="utf-8")
    assert _run(ruim, "b", "Broker B", "/b") == 1
    assert ruim.read_text(encoding="utf-8") == '[{"id": "main",'   # intacto


def test_saida_e_lida_de_volta_pelo_backend(arquivo):
    """O que este script grava tem que virar Account no config.py."""
    from app.config import Account
    _run(arquivo, "b", "Broker B", "/b/app_state")
    accs = [Account(**a) for a in json.loads(arquivo.read_text(encoding="utf-8"))]
    assert [a.id for a in accs] == ["main", "b"]
    assert accs[0].secret() == "s3nha" and accs[1].files_dir == "/b/app_state"
