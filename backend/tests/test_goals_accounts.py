"""Metas × contas: cada mesa tem as regras dela, e elas não se misturam.

Duas contas no app (a mesa numa, a corretora na outra) significam DOIS
desafios diferentes ao mesmo tempo. O que a aba Metas mostra é o da conta
selecionada no topo — e o desafio da outra não some do app, está na conta
dele.
"""
import json

import pytest
from fastapi.testclient import TestClient

from app import goals
from app.config import settings
from app.main import app


def _ch(cid, account_id, label=None):
    return {"id": cid, "label": label or cid, "firm": "X", "account_id": account_id,
            "start_balance": 10000, "rules": {"min_trading_days": 5},
            "plan": {"daily_target": 100, "rr": 2}}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """MOCK=1 dá duas contas ("demo" e "demo2") — o cenário do usuário."""
    monkeypatch.setattr(settings, "api_token", "tok")
    monkeypatch.setattr(settings, "mock", True)
    monkeypatch.setattr(goals, "_DIR", tmp_path)
    monkeypatch.setattr(goals, "_FILE", tmp_path / "challenges.json")
    return TestClient(app)


def _grava(*chs):
    goals.save([goals.normalize(c) for c in chs])


def _ids(client, conta=None):
    p = {"token": "tok"}
    if conta:
        p["account"] = conta
    r = client.get("/api/goals", params=p)
    assert r.status_code == 200
    return r.json(), [c["id"] for c in r.json()["challenges"]]


def test_cada_conta_ve_o_desafio_dela(client):
    _grava(_ch("mesa", "demo", "Upcomers"), _ch("corretora", "demo2", "Hantec"))
    _, a = _ids(client, "demo")
    _, b = _ids(client, "demo2")
    assert a == ["mesa"] and b == ["corretora"]


def test_desafio_sem_amarra_aparece_nas_duas(client):
    """Quem só tinha uma conta nunca preencheu o campo — não pode perder a tela."""
    _grava(_ch("solto", ""), _ch("mesa", "demo"))
    _, a = _ids(client, "demo")
    _, b = _ids(client, "demo2")
    assert a == ["solto", "mesa"] and b == ["solto"]


def test_sem_amarra_e_avaliado_na_conta_ATIVA(client):
    """Era avaliado sempre na PRIMEIRA conta configurada, com a tela na outra.

    Com uma conta só dava no mesmo; com duas, o desafio da mesa passava a ser
    medido pelo histórico da corretora sem nada dizendo isso na tela.
    """
    _grava(_ch("solto", ""))
    corpo, _ = _ids(client, "demo2")
    st = corpo["states"][0]
    assert st["account_id"] == "demo2"
    assert st["account_bound"] is False and st["account_missing"] is None


def test_amarrado_e_avaliado_na_conta_dele_mesmo_com_a_tela_na_outra(client):
    _grava(_ch("mesa", "demo"), _ch("solto", ""))
    corpo, ids = _ids(client, "demo2")
    assert ids == ["solto"]                     # o da "demo" não aparece aqui
    corpo, _ = _ids(client, "demo")
    mesa = next(s for s in corpo["states"] if s["id"] == "mesa")
    assert mesa["account_id"] == "demo" and mesa["account_bound"] is True


def test_conta_que_sumiu_nao_deixa_o_desafio_orfao_invisivel(client):
    """Conta renomeada: o desafio some da conta certa e não está em nenhuma.

    Sem isto ele ficaria no challenges.json sem tela por onde reamarrar.
    """
    _grava(_ch("velho", "conta-que-nao-existe"))
    for conta in ("demo", "demo2"):
        corpo, ids = _ids(client, conta)
        assert ids == ["velho"]
        st = corpo["states"][0]
        assert st["account_missing"] == "conta-que-nao-existe"
        assert st["account_id"] == conta        # os números são da conta ATIVA
        assert st["account_label"]


def test_a_resposta_diz_de_qual_conta_e_a_lista(client):
    _grava(_ch("mesa", "demo"))
    corpo, _ = _ids(client, "demo")
    assert corpo["account_id"] == "demo" and corpo["account_label"] == "Demo A"
    assert corpo["accounts_total"] == 2


def test_arquivado_continua_fora_dos_states(client):
    ch = _ch("mesa", "demo")
    ch["archived"] = True
    _grava(ch)
    corpo, ids = _ids(client, "demo")
    assert ids == ["mesa"] and corpo["states"] == []


def test_salvar_um_desafio_de_outra_conta_nao_quebra(client):
    """POST /api/goals com a tela na conta A e o desafio amarrado na B."""
    r = client.post("/api/goals", params={"token": "tok", "account": "demo"},
                    json=_ch("corretora", "demo2"))
    assert r.status_code == 200
    st = r.json()["state"]
    assert st["account_id"] == "demo2" and st["account_bound"] is True
    # e ele não passa a aparecer na conta que estava na tela
    _, ids = _ids(client, "demo")
    assert ids == []
