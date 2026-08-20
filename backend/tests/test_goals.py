"""Metas: o motor de regras das mesas.

Aritmética com dinheiro real — não é lugar de confiar no olho. O caso de
referência é a Upcomers Oracle do tracker HTML que originou a feature; os
demais existem para provar que o motor é GENÉRICO, e não a Oracle disfarçada
de configuração.
"""
import json

import pytest

from app import goals
from app.goals import day_cap, days_left, evaluate, normalize


ORACLE = {
    "id": "oracle", "label": "Oracle 50k", "firm": "Upcomers",
    "goal": "payout", "start_balance": 50000, "start_date": "2026-08-01",
    "rules": {
        "min_total_profit_pct": 1.0,      # 500
        "min_trading_days": 5,
        "min_day_profit_pct": 0.5,        # 250
        "consistency_max_day_pct": 20,
        "max_daily_loss_pct": 4.0,        # 2000
        "max_total_loss_pct": 8.0,        # 4000
        "drawdown_basis": "static",
    },
    "plan": {"daily_target": 300, "rr": 2},
}


def dias(*nets, ini="2026-08-03"):
    """Uma linha por dia útil a partir de `ini`."""
    from datetime import date, timedelta
    d = date.fromisoformat(ini)
    out = []
    for n in nets:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        out.append({"date": d.isoformat(), "net": float(n), "trades": 3})
        d += timedelta(days=1)
    return out


def conta(equity=50000.0, balance=None, profit=0.0):
    return {"account": {"equity": equity, "balance": balance if balance is not None else equity,
                        "profit": profit}}


# ---------------- days_left ----------------

def dl(total, best, valid, meta=300, need=5, mint=500, lim=0.20):
    return days_left(total, best, valid, meta=meta, need_days=need,
                     min_total=mint, limite=lim)


def test_do_zero_a_consistencia_manda():
    """Do zero, 5 dias de 300 dão 1500 de lucro — mas o melhor dia (300) seria
    20% exatos disso, e a regra é ABAIXO de 20%. Por isso 6, não 5."""
    assert dl(0, 0, 0) == 6


def test_cinco_dias_iguais_nao_bastam():
    """Estado depois de 5 dias de 300: lucro 1500, melhor 300, 5 válidos.
    300/1500 = 20% cravado, que não passa. Falta mais um dia."""
    assert dl(1500, 300, 5) == 1


def test_um_dia_grande_custa_caro():
    """Um dia de 900 exige PASSAR de 4500 de lucro total para caber nos 20% —
    o erro que o teto do dia existe para evitar. 12 dias dão 4500 cravados,
    que é 20% exatos e reprova; por isso 13."""
    k = dl(900, 900, 1)
    assert k == 13
    assert 900 / (900 + k * 300) < 0.20
    assert 900 / (900 + 12 * 300) == 0.20     # o dia a menos empata, e empatar reprova


def test_dia_negativo_custa_dobrado():
    """Não conta como válido E derruba o acumulado."""
    sem = dl(1200, 300, 4)
    com = dl(1200 - 300, 300, 4)         # um dia -300 no meio
    assert com > sem


def test_dias_validos_podem_mandar_sozinhos():
    """Lucro e consistência resolvidos, mas faltam dias válidos."""
    assert dl(10000, 300, 1, mint=500, lim=0.20) == 4


def test_sem_meta_nao_da_pra_projetar():
    assert dl(0, 0, 0, meta=0) is None


def test_need_days_e_o_limite_sao_independentes():
    """O `1/L` vale 5 quando o limite é 20%, e o tracker original usava a
    constante "5 dias" nas duas contas por coincidência numérica. Uma mesa com
    10 dias mínimos e limite de 25% quebraria essa conta."""
    k = dl(0, 0, 0, meta=100, need=10, mint=0, lim=0.25)
    # consistência: k > (100/0.25 - 0)/100 = 4  -> 5; dias válidos exige 10
    assert k == 10
    # e com poucos dias mínimos, quem manda é a consistência
    assert dl(0, 0, 0, meta=100, need=2, mint=0, lim=0.25) == 5


# ---------------- day_cap ----------------

def test_teto_do_dia_nao_aumenta_os_dias_que_faltam():
    """Definição do teto: o maior resultado de hoje que mantém o `days_left`."""
    total, best, valid = 1200.0, 300.0, 4
    k = dl(total, best, valid)
    teto = day_cap(total, best, valid, meta=300, need_days=5,
                   min_total=500, limite=0.20)
    # fechando o dia NO teto, hoje conta e sobra um dia a menos
    assert dl(total + teto, max(best, teto), valid + 1) == k - 1
    # um centavo acima, o dia deixa de caber e o prazo não anda
    acima = round(teto + 0.01, 2)
    assert dl(total + acima, max(best, acima), valid + 1) > k - 1


def test_teto_do_dia_e_alcancavel():
    """O limite da regra é aberto (estritamente abaixo). Um teto que reprova
    quando você o acerta não serve de alvo — o valor devolvido tem que passar."""
    total = 1200.0
    teto = day_cap(total, 300.0, 4, meta=300, need_days=5, min_total=500, limite=0.20)
    k = dl(total, 300.0, 4)
    total_final = total + teto + (k - 1) * 300
    assert teto / total_final < 0.20


def test_teto_bate_com_a_formula_do_tracker():
    """Com L=20%, a fórmula do tracker é (T + (k−1)·M)/4 — mas ela dá o limite
    ABERTO. O nosso teto é o maior centavo abaixo dele, então fica no máximo
    um centavo menor."""
    total, best, valid = 1200.0, 300.0, 4
    k = dl(total, best, valid)
    limite_aberto = (total + (k - 1) * 300) / 4
    teto = day_cap(total, best, valid, meta=300, need_days=5,
                   min_total=500, limite=0.20)
    assert teto < limite_aberto
    assert limite_aberto - teto <= 0.01


def test_sem_regra_de_consistencia_nao_ha_teto():
    assert day_cap(1000, 300, 3, meta=300, need_days=5,
                   min_total=500, limite=None) is None


# ---------------- avaliação ----------------

def test_dia_valido_e_regua_de_lucro_no_liquido():
    st = evaluate(ORACLE, dias(300, 249.99, -400, 250), conta())
    validos = [d["valid"] for d in st["days"]]
    assert validos == [True, False, False, True]   # 249,99 não chega em 250
    assert st["totals"]["valid_days"] == 2


def test_acumulado_e_participacao_de_cada_dia():
    st = evaluate(ORACLE, dias(400, 600), conta())
    assert [d["cum"] for d in st["days"]] == [400.0, 1000.0]
    assert st["days"][1]["share_pct"] == 60.0
    assert st["totals"]["best_day_pct"] == 60.0


def test_checklist_so_traz_regra_configurada():
    """Mesa sem consistência não deve ganhar uma linha de consistência."""
    ch = json.loads(json.dumps(ORACLE))
    ch["rules"]["consistency_max_day_pct"] = None
    ids = {c["id"] for c in evaluate(ch, dias(300), conta())["checks"]}
    assert "consistency" not in ids
    assert {"min_total", "min_days", "max_daily_loss", "max_total_loss"} <= ids


def test_progresso_conta_regras_e_nao_lucro():
    """Dobrar o alvo com dias válidos faltando não é 100% de progresso — foi
    exatamente o que a primeira versão mostrava."""
    st = evaluate(ORACLE, dias(2000), conta())
    assert st["progress_profit"] == 1.0        # lucro muito acima do mínimo
    assert st["progress"] < 1.0                # mas as regras não estão cumpridas
    assert st["checks_done"] < st["checks_total"]


def test_liberado_quando_tudo_fecha():
    """5 dias de 300 mais um sexto pequeno: lucro 1550, melhor 300 (19,4%)."""
    st = evaluate(ORACLE, dias(300, 300, 300, 300, 300, 260), conta(equity=51550))
    assert st["totals"]["valid_days"] == 6
    assert st["totals"]["best_day_pct"] < 20
    assert st["targets"]["days_left"] == 0
    assert st["status"] == "liberado"
    assert all(c["ok"] for c in st["checks"])


# ---------------- drawdown ----------------

def test_dd_estatico_nasce_do_saldo_inicial():
    st = evaluate(ORACLE, dias(1000), conta(equity=51000))
    assert st["totals"]["dd_floor"] == 46000.0        # 50000 - 8%
    assert st["targets"]["dd_room_total"] == 5000.0   # 51000 - 46000


def test_dd_trailing_sobe_com_o_pico_e_aperta_o_dia_seguinte():
    """O piso do trailing nunca desce: um dia bom ENCURTA a folga de amanhã —
    é o que pega gente desprevenida."""
    ch = json.loads(json.dumps(ORACLE))
    ch["rules"]["drawdown_basis"] = "trailing"
    parado = evaluate(ch, dias(0), conta(equity=50000))
    subiu = evaluate(ch, dias(3000), conta(equity=53000))
    assert parado["totals"]["dd_floor"] == 46000.0
    assert subiu["totals"]["dd_floor"] == 49000.0     # pico 53000 - 4000
    # a folga em dinheiro é a MESMA, mas o piso subiu: devolver o lucro reprova
    assert subiu["targets"]["dd_room_total"] == parado["targets"]["dd_room_total"]
    assert subiu["totals"]["dd_floor"] > ch["start_balance"] - 4000


def test_dd_eod_trailing_usa_o_pico_de_FECHAMENTO():
    """Equity intraday alta não levanta o piso; só o fim do dia."""
    ch = json.loads(json.dumps(ORACLE))
    ch["rules"]["drawdown_basis"] = "eod_trailing"
    st = evaluate(ch, dias(1000), conta(equity=55000))   # equity muito acima
    assert st["totals"]["dd_floor"] == 47000.0           # 51000 (fim do dia) - 4000


def test_flutuante_entra_na_folga_do_dia():
    """A mesa mede a equity — não espera eu fechar a posição."""
    fechado = evaluate(ORACLE, dias(-500), conta(profit=0))
    aberto = evaluate(ORACLE, dias(-500), conta(profit=-800))
    assert fechado["targets"]["dd_room_today"] == 1500.0     # 2000 - 500
    assert aberto["targets"]["dd_room_today"] == 700.0       # 2000 - 1300


def test_estouro_do_limite_vira_status_violado():
    st = evaluate(ORACLE, dias(-2500), conta(equity=47500))
    assert st["targets"]["dd_room_today"] < 0
    assert st["status"] == "violado"


def test_atencao_quando_a_folga_aperta():
    st = evaluate(ORACLE, dias(-1600), conta(equity=48400))
    assert st["status"] == "atencao"        # sobram 400 de 2000 (20%)


# ---------------- stop e metas do dia ----------------

def test_stop_respeita_o_limite_da_mesa_quando_ele_vem_antes():
    """Mirar a minha meta não adianta se a mesa corta antes."""
    folgado = evaluate(ORACLE, dias(0), conta())
    assert folgado["targets"]["day_stop"] == -300.0     # a minha meta

    apertado = evaluate(ORACLE, dias(-1900), conta(equity=48100))
    assert apertado["targets"]["day_stop"] == -100.0    # o que a mesa deixa


def test_alvo_de_lucro_entra_na_projecao():
    """Desafio de fase mirando só o lucro mínimo diria "0 dias" de cara."""
    ch = json.loads(json.dumps(ORACLE))
    ch["goal"] = "challenge"
    ch["rules"]["profit_target_pct"] = 8.0        # 4000
    ch["rules"]["min_total_profit_pct"] = None
    ch["rules"]["consistency_max_day_pct"] = None  # fase costuma não ter
    st = evaluate(ch, dias(1000), conta(equity=51000))
    assert st["targets"]["days_left"] == 10       # (4000-1000)/300 = 10


# ---------------- dias manuais e recorte ----------------

def test_state_recorta_pelo_inicio_do_desafio():
    """Trade anterior ao começo pertence a outro ciclo."""
    report = [{"date": "2026-07-20", "net": 999.0, "trades": 1},
              {"date": "2026-08-05", "net": 300.0, "trades": 3}]
    st = goals.state(ORACLE, report, conta())
    assert [d["date"] for d in st["days"]] == ["2026-08-05"]
    assert st["totals"]["profit"] == 300.0


def test_dia_manual_entra_marcado_e_nao_duplica():
    ch = json.loads(json.dumps(ORACLE))
    ch["manual_days"] = [{"date": "2026-08-04", "net": 125.87},
                         {"date": "2026-08-05", "net": 999.0}]   # já existe
    report = [{"date": "2026-08-05", "net": 300.0, "trades": 3}]
    st = goals.state(ch, report, conta())
    assert [(d["date"], d["net"], d["manual"]) for d in st["days"]] == [
        ("2026-08-04", 125.87, True), ("2026-08-05", 300.0, False)]


# ---------------- persistência ----------------

def test_crud_do_desafio(tmp_path, monkeypatch):
    monkeypatch.setattr(goals, "_DIR", tmp_path)
    monkeypatch.setattr(goals, "_FILE", tmp_path / "challenges.json")
    assert goals.load() == []
    goals.upsert(ORACLE)
    assert [c["id"] for c in goals.load()] == ["oracle"]

    goals.upsert({**ORACLE, "label": "Renomeado"})
    assert len(goals.load()) == 1 and goals.load()[0]["label"] == "Renomeado"

    assert goals.delete("oracle") is True
    assert goals.delete("oracle") is False
    assert goals.load() == []


def test_arquivo_corrompido_nao_derruba(tmp_path, monkeypatch):
    monkeypatch.setattr(goals, "_FILE", tmp_path / "challenges.json")
    (tmp_path / "challenges.json").write_text("{lixo")
    assert goals.load() == []


def test_desafio_sem_id_e_recusado(tmp_path, monkeypatch):
    monkeypatch.setattr(goals, "_DIR", tmp_path)
    monkeypatch.setattr(goals, "_FILE", tmp_path / "challenges.json")
    with pytest.raises(ValueError):
        goals.upsert({"label": "sem id"})


def test_normalize_conserta_o_que_vem_torto():
    n = normalize({"id": "x", "goal": "inventado", "rules": {"drawdown_basis": "??"}})
    assert n["goal"] == "payout"
    assert n["rules"]["drawdown_basis"] == "static"
    assert n["label"] == "Desafio"
    assert n["rules"]["consistency_max_day_pct"] is None


def test_presets_tem_a_forma_que_o_motor_espera():
    from app.goals_presets import PRESETS
    assert PRESETS
    ids = [p["preset_id"] for p in PRESETS]
    assert len(ids) == len(set(ids)), "preset_id repetido"
    for p in PRESETS:
        n = normalize({**p, "id": p["preset_id"]})
        assert n["start_balance"] > 0
        assert set(n["rules"]) == set(goals._RULES_DEFAULT)
        # todo preset tem que produzir uma avaliação, mesmo sem nenhum dia
        st = evaluate(n, [], conta(equity=n["start_balance"]))
        assert st["status"] in ("ok", "atencao", "violado", "liberado")


# ---------------- rota ----------------

def test_api_goals_ciclo_completo(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    monkeypatch.setattr(goals, "_DIR", tmp_path)
    monkeypatch.setattr(goals, "_FILE", tmp_path / "challenges.json")
    c = TestClient(app)
    p = {"token": "tok-teste"}

    assert c.get("/api/goals", params=p).json()["challenges"] == []
    assert c.get("/api/goals/presets", params=p).json()["presets"]

    r = c.post("/api/goals", params=p, json={**ORACLE, "start_balance": 10000})
    assert r.status_code == 200
    st = r.json()["state"]
    assert st["id"] == "oracle"
    assert st["totals"]["traded_days"] > 0        # veio do histórico mock
    assert st["history_ok"] is True

    assert len(c.get("/api/goals", params=p).json()["states"]) == 1
    assert c.request("DELETE", "/api/goals/oracle", params=p).json()["ok"] is True
    assert c.get("/api/goals", params=p).json()["challenges"] == []


def test_api_goals_recusa_sem_id(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(goals, "_DIR", tmp_path)
    monkeypatch.setattr(goals, "_FILE", tmp_path / "challenges.json")
    r = TestClient(app).post("/api/goals", params={"token": "tok-teste"}, json={"label": "x"})
    assert r.status_code == 400
