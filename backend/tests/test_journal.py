"""Diário: notas por dia, etiquetas e o cruzamento com o resultado.

O valor da feature não é guardar texto — é o `by_tag`, que responde "quanto
rendem os dias marcados `apressado`". Os casos aqui protegem principalmente
esse cruzamento e a normalização das etiquetas, que é o que impede
"Apressado" e "apressado " de virarem duas linhas na soma.
"""
import pytest

from app import journal
from app.journal import by_tag, clean_tags, merge_days


@pytest.fixture(autouse=True)
def _dir(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "_DIR", tmp_path)


def dia(data, net, trades=3):
    return {"date": data, "net": net, "trades": trades, "wins": 1, "losses": 0, "cum": net}


# ---------------- etiquetas ----------------


def test_etiqueta_vira_minuscula_sem_espaco():
    """"Apressado" e "apressado " têm que cair na MESMA linha da soma."""
    assert clean_tags(["Apressado", "  apressado  "]) == ["apressado"]
    assert clean_tags(["Fora Do Plano"]) == ["fora-do-plano"]
    assert clean_tags(["cesta USD!!"]) == ["cesta-usd"]


def test_acento_sobrevive():
    """Português tem acento; trocar por hífen deixaria `panico` e `pânico`
    como marcas diferentes conforme o teclado do dia."""
    assert clean_tags(["Pânico", "ansiedade"]) == ["pânico", "ansiedade"]


def test_etiqueta_vazia_e_lixo_somem():
    """`None` virava a etiqueta "none" — lixo do cliente não pode virar marca
    com nome plausível, porque ela apareceria somando dias na tela."""
    assert clean_tags(["", "   ", "!!!", None, True, {"a": 1}]) == []
    assert clean_tags("nem é lista") == []


def test_teto_de_etiquetas():
    assert len(clean_tags([f"t{i}" for i in range(50)])) == 12


# ---------------- gravação ----------------


def test_grava_e_le():
    journal.put("days", "2026-08-17",
                {"text": "Segui o plano.", "tags": ["Calmo"], "mood": 4, "discipline": 5}, "a")
    d = journal.load("a")["days"]["2026-08-17"]
    assert d["text"] == "Segui o plano."
    assert d["tags"] == ["calmo"]
    assert d["mood"] == 4 and d["discipline"] == 5


def test_escala_e_grampeada_em_1_a_5():
    journal.put("days", "2026-08-17", {"mood": 99, "discipline": -3}, "a")
    d = journal.load("a")["days"]["2026-08-17"]
    assert d["mood"] == 5 and d["discipline"] == 1


def test_escala_invalida_vira_nulo_e_nao_zero():
    """`0` seria uma nota; "não respondi" é outra coisa."""
    journal.put("days", "2026-08-17", {"text": "x", "mood": "sei lá"}, "a")
    assert journal.load("a")["days"]["2026-08-17"]["mood"] is None


def test_nota_esvaziada_e_apagada():
    """Entrada sem nada dentro viraria linha fantasma na lista."""
    journal.put("days", "2026-08-17", {"text": "erro meu"}, "a")
    assert "2026-08-17" in journal.load("a")["days"]
    journal.put("days", "2026-08-17", {"text": "", "tags": [], "mood": None, "discipline": None}, "a")
    assert journal.load("a")["days"] == {}


def test_contas_nao_se_misturam():
    journal.put("days", "2026-08-17", {"text": "conta A"}, "a")
    journal.put("days", "2026-08-17", {"text": "conta B"}, "b")
    assert journal.load("a")["days"]["2026-08-17"]["text"] == "conta A"
    assert journal.load("b")["days"]["2026-08-17"]["text"] == "conta B"


def test_id_de_conta_nao_escapa_da_pasta(tmp_path):
    """`../` num id não pode escrever fora de data/."""
    journal.put("days", "2026-08-17", {"text": "x"}, "../../etc/passwd")
    assert not (tmp_path.parent / "etc").exists()
    assert list(tmp_path.glob("journal_*.json"))


def test_kind_invalido_e_recusado():
    with pytest.raises(ValueError):
        journal.put("qualquer", "k", {"text": "x"}, "a")


def test_chave_vazia_e_recusada():
    with pytest.raises(ValueError):
        journal.put("days", "  ", {"text": "x"}, "a")


def test_arquivo_corrompido_nao_derruba(tmp_path):
    (tmp_path / "journal_a.json").write_text("{lixo")
    assert journal.load("a") == {"days": {}, "trades": {}}


def test_nota_de_trade_e_lista_separada():
    journal.put("trades", "44120", {"text": "entrei contra a cesta"}, "a")
    d = journal.load("a")
    assert d["trades"]["44120"]["text"] == "entrei contra a cesta"
    assert d["days"] == {}


# ---------------- o cruzamento ----------------


def test_soma_por_etiqueta():
    diario = {"days": {
        "2026-08-17": {"tags": ["apressado"]},
        "2026-08-18": {"tags": ["apressado"]},
        "2026-08-19": {"tags": ["calmo"]},
    }}
    dias = [dia("2026-08-17", -100.0), dia("2026-08-18", -50.0), dia("2026-08-19", 200.0)]
    g = {x["tag"]: x for x in by_tag(dias, diario)}
    assert g["apressado"]["days"] == 2
    assert g["apressado"]["net"] == -150.0
    assert g["apressado"]["avg"] == -75.0
    assert g["apressado"]["win_rate"] == 0.0
    assert g["calmo"]["net"] == 200.0


def test_dia_com_duas_etiquetas_conta_nas_duas():
    """Não é partilha do lucro: a pergunta é "quanto rendem os dias com esta
    marca", e o dia inteiro tem as duas marcas."""
    diario = {"days": {"2026-08-17": {"tags": ["apressado", "cesta-usd"]}}}
    g = {x["tag"]: x for x in by_tag([dia("2026-08-17", 90.0)], diario)}
    assert g["apressado"]["net"] == 90.0
    assert g["cesta-usd"]["net"] == 90.0


def test_ordena_do_pior_pro_melhor():
    """O que dói vem primeiro — é o que se quer descobrir."""
    diario = {"days": {"2026-08-17": {"tags": ["bom"]}, "2026-08-18": {"tags": ["ruim"]}}}
    dias = [dia("2026-08-17", 300.0), dia("2026-08-18", -400.0)]
    assert [x["tag"] for x in by_tag(dias, diario)] == ["ruim", "bom"]


def test_dia_sem_nota_fica_fora_da_soma():
    assert by_tag([dia("2026-08-17", 100.0)], {"days": {}}) == []


# ---------------- junção ----------------


def test_merge_traz_a_nota_junto_do_dia():
    diario = {"days": {"2026-08-17": {"text": "n", "tags": ["x"]}}}
    linhas = merge_days([dia("2026-08-17", 50.0)], diario)
    assert linhas[0]["net"] == 50.0
    assert linhas[0]["note"]["text"] == "n"


def test_dia_sem_trade_mas_com_nota_aparece():
    """"não operei porque…" é informação, e sumiria se a lista viesse só do
    histórico."""
    diario = {"days": {"2026-08-16": {"text": "fiquei de fora"}}}
    linhas = merge_days([dia("2026-08-17", 50.0)], diario)
    assert [x["date"] for x in linhas] == ["2026-08-17", "2026-08-16"]
    assert linhas[1]["net"] == 0.0 and linhas[1]["trades"] == 0


def test_merge_vem_do_mais_recente_pro_mais_antigo():
    dias = [dia("2026-08-16", 1.0), dia("2026-08-18", 2.0), dia("2026-08-17", 3.0)]
    assert [x["date"] for x in merge_days(dias, {"days": {}})] == [
        "2026-08-18", "2026-08-17", "2026-08-16"]


# ---------------- rotas ----------------


def test_api_journal_ciclo(monkeypatch):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    c = TestClient(app)
    p = {"token": "tok-teste"}

    j = c.get("/api/journal", params=p).json()
    assert j["days"] and all(d["note"] is None for d in j["days"])
    data = j["days"][0]["date"]

    r = c.post("/api/journal", params=p,
               json={"kind": "days", "key": data,
                     "entry": {"text": "ok", "tags": ["Teste Um"], "discipline": 3}})
    assert r.status_code == 200
    assert r.json()["entry"]["tags"] == ["teste-um"]

    j = c.get("/api/journal", params=p).json()
    assert j["days"][0]["note"]["text"] == "ok"
    assert [t["tag"] for t in j["tags"]] == ["teste-um"]


def test_api_journal_recusa_kind_invalido(monkeypatch):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    r = TestClient(app).post("/api/journal", params={"token": "tok-teste"},
                             json={"kind": "outro", "key": "x", "entry": {}})
    assert r.status_code == 400


def test_api_diag(monkeypatch):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    j = TestClient(app).get("/api/diag", params={"token": "tok-teste"}).json()
    assert j["mock"] is True
    assert set(j["stale_limits"]) == {"css", "ifm", "atr", "account"}
    a = j["accounts"][0]
    assert set(a["sources"]) == {"css", "ifm", "atr"}
    assert a["history"]["ok"] is True
    # o diagnóstico existe pra dizer o estado da execução sem ir ao servidor
    assert a["exec"]["kill"] is False
    assert j["exec_enabled"] is False
