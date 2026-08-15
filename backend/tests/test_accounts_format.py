"""O formato do accounts.json: o app e o deploy/ têm que ler o MESMO conjunto."""
import importlib.util
import json
from pathlib import Path

import pytest

from app import config
from app.config import Account, settings

_SPEC = importlib.util.spec_from_file_location(
    "add_account", Path(__file__).resolve().parent.parent.parent / "deploy" / "add_account.py")
add_account = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(add_account)

CANONICO = [{"id": "main", "label": "A", "files_dir": "/a"}]

ACEITAS = [
    ("lista canônica", CANONICO),
    ("embrulhado em accounts", {"accounts": CANONICO}),
    ("uma conta só, sem lista", {"id": "main", "label": "A", "files_dir": "/a"}),
    ("mapa id -> conta", {"main": {"label": "A", "files_dir": "/a"}}),
]
RECUSADAS = ["texto", 42, ["nao-é-objeto"], {}, {"x": 1}]


@pytest.mark.parametrize("nome,dado", ACEITAS, ids=[n for n, _ in ACEITAS])
def test_as_duas_pontas_aceitam_a_mesma_forma(nome, dado):
    do_app = config.normalize_accounts(dado)
    do_deploy = add_account.normalize(dado)
    assert do_app == do_deploy
    assert [a["id"] for a in do_app] == ["main"]
    assert Account(**do_app[0]).files_dir == "/a"      # e vira Account de verdade


@pytest.mark.parametrize("dado", RECUSADAS)
def test_as_duas_pontas_recusam_o_mesmo_lixo(dado):
    for fn in (config.normalize_accounts, add_account.normalize):
        with pytest.raises(ValueError):
            fn(dado)


def test_backend_avisa_em_vez_de_cair_calado(tmp_path, monkeypatch, capsys):
    """accounts.json quebrado derrubava pra conta única SEM dizer nada."""
    ruim = tmp_path / "accounts.json"
    ruim.write_text('{"nao": "e uma conta"}', encoding="utf-8")
    monkeypatch.setattr(config, "_ACCOUNTS_FILE", ruim)
    monkeypatch.setattr(config, "_avisado", set())
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "mt5_files_dir", "/fallback")
    accs = config.get_accounts()
    assert [a.id for a in accs] == ["main"] and accs[0].files_dir == "/fallback"
    erro = capsys.readouterr().err
    assert "ilegível" in erro and str(ruim) in erro
    config.get_accounts()                              # não repete o aviso
    assert capsys.readouterr().err == ""


def test_arquivo_em_forma_alternativa_e_lido_pelo_app(tmp_path, monkeypatch):
    alt = tmp_path / "accounts.json"
    alt.write_text(json.dumps({"accounts": [
        {"id": "c1", "label": "Conta 1", "data_dir": "/d", "trade_dir": "/t"}]}), encoding="utf-8")
    monkeypatch.setattr(config, "_ACCOUNTS_FILE", alt)
    monkeypatch.setattr(settings, "mock", False)
    acc = config.get_accounts()[0]
    assert (acc.id, acc.data, acc.trade, acc.split) == ("c1", "/d", "/t", True)
