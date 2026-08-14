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
    """O que este script grava tem que virar Account no config.py.

    A entrada "main" da fixture carrega `login`/`wine_prefix`/`password`, sobra
    do sistema de relogin que saiu: um accounts.json de verdade ainda tem esses
    campos, e eles têm que ser IGNORADOS sem quebrar a leitura.
    """
    from app.config import Account
    _run(arquivo, "b", "Broker B", "/b/app_state")
    accs = [Account(**a) for a in json.loads(arquivo.read_text(encoding="utf-8"))]
    assert [a.id for a in accs] == ["main", "b"]
    assert accs[0].files_dir == "/a/app_state" and accs[1].files_dir == "/b/app_state"
    assert not hasattr(accs[0], "password")


# ---- descoberta de terminais já instalados ----

def _prefixo(home, nome, login=None, server="Broker-Srv", com_app_state=True):
    mt5 = home / nome / "drive_c" / "Program Files" / "MetaTrader 5"
    mt5.mkdir(parents=True)
    if com_app_state:
        app_state = mt5 / "MQL5" / "Files" / "app_state"
        app_state.mkdir(parents=True)
        if login:
            (app_state / "account_state.json").write_text(
                json.dumps({"account": {"login": login, "server": server}}), encoding="utf-8")
    return mt5


def test_discover_acha_os_terminais_e_de_quem_sao(tmp_path):
    _prefixo(tmp_path, ".wine", login=5053103025, server="BrokerA-Live")
    _prefixo(tmp_path, ".wine-brokerB", login=7788990, server="BrokerB-Live")
    _prefixo(tmp_path, ".wine-novo", com_app_state=False)      # instalado, sem exportar
    (tmp_path / ".wine-vazio").mkdir()                          # prefixo sem MT5
    achados = add_account.discover(tmp_path)
    assert [a["id"] for a in achados] == ["main", "brokerB", "novo"]
    assert achados[0]["label"] == "BrokerA-Live - 5053103025"   # rótulo vem do MT5
    assert achados[1]["files_dir"].endswith(".wine-brokerB/drive_c/Program Files/"
                                            "MetaTrader 5/MQL5/Files/app_state")
    assert achados[2]["label"] == "Conta novo" and achados[2]["exporta"] is False


def test_discover_write_registra_todos_de_uma_vez(tmp_path, arquivo):
    home = tmp_path / "home"; home.mkdir()
    _prefixo(home, ".wine", login=5053103025, server="BrokerA-Live")
    _prefixo(home, ".wine-brokerB", login=7788990, server="BrokerB-Live")
    rc = add_account.main(["--discover", "--write", "--home", str(home), "--file", str(arquivo)])
    assert rc == 0
    accs = json.loads(arquivo.read_text(encoding="utf-8"))
    assert [a["id"] for a in accs] == ["main", "brokerB"]
    # "main" já existia no arquivo: não pode ter sido sobrescrita
    assert accs[0]["label"] == "Broker A" and accs[0]["password"] == "s3nha"
    assert accs[1]["label"] == "BrokerB-Live - 7788990"


def test_discover_aceita_prefixo_fora_do_home(tmp_path):
    fora = tmp_path / "disco2" / "mt5-prod"
    fora.mkdir(parents=True)
    _prefixo(fora.parent, "mt5-prod", login=42, server="X-Live")
    home = tmp_path / "home"; home.mkdir()
    achados = add_account.discover(home, [str(fora)])
    assert [a["id"] for a in achados] == ["mt5-prod"] and achados[0]["login"] == 42
