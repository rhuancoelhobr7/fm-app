"""Metas: o motor de regras das mesas.

Aritmética com dinheiro real — não é lugar de confiar no olho. O caso de
referência é a Upcomers Oracle do tracker HTML que originou a feature; os
demais existem para provar que o motor é GENÉRICO, e não a Oracle disfarçada
de configuração.
"""
import json

import pytest

from app import goals, goals_presets
from app.goals import day_cap, days_left, evaluate, normalize


def _check(st, cid):
    """A linha do checklist com este id, ou None se a regra não foi configurada."""
    return next((c for c in st["checks"] if c["id"] == cid), None)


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


def test_medidor_estourado_nao_se_disfarca_de_100_por_cento():
    """A regra quebrada tem que DIZER o quanto quebrou.

    `frac` tem teto de 1 porque é o que desenha o arco (não existe mais que a
    volta inteira). Se a tela escrevesse o número do meio do anel a partir
    dela, um melhor-dia em 37,8% de um limite de 20% — quase o DOBRO —
    apareceria como "100%" bem em cima de um valor dizendo "37,8% de 20,0%":
    dois números para o mesmo fato, discordando, e o pior deles subestimando
    a quebra. Daí o `frac_raw`, sem teto.
    """
    # 300 + 200 + 293,60 = 793,60; melhor dia 300 = 37,8% (limite 20%)
    st = evaluate(ORACLE, dias(300, 200, 293.60), conta())
    cons = next(c for c in st["checks"] if c["id"] == "consistency")

    assert cons["ok"] is False
    assert cons["current"] == 37.8                  # o que a tela escreve embaixo
    assert cons["frac"] == 1.0                      # o arco: cheio, sem passar
    assert round(cons["frac_raw"], 3) == 1.89       # o número: 189% do limite


def test_frac_e_sempre_o_frac_raw_com_teto():
    """O contrato entre os dois campos, em todo medidor de todo desafio.

    `frac` é para DESENHAR (0..1) e `frac_raw` é para LER. Passar de 1 é
    normal e acontece nos dois sentidos: consumo estourado (drawdown além do
    limite) e progresso de sobra (lucro 3,5x o mínimo). O que não pode é o
    par divergir de outro jeito — aí um dos dois estaria mentindo.
    """
    for nets in [(300, 200, 293.60), (300, 300, 300, 300, 300, 260), (-900,), (50,)]:
        st = evaluate(ORACLE, dias(*nets), conta(equity=51550))
        assert st["checks"], nets
        for c in st["checks"]:
            if c["frac"] is None:
                assert c["frac_raw"] is None, (nets, c["id"])
                continue
            assert c["frac"] == min(1.0, max(0.0, c["frac_raw"])), (nets, c["id"])
            assert 0.0 <= c["frac"] <= 1.0, (nets, c["id"])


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


# ---------------- perda máxima por trade ----------------


def _com_pior(dias):
    """Linhas de dia carregando o pior trade de cada uma."""
    return [{"date": d, "net": n, "trades": 3, "worst": w} for d, n, w in dias]


def test_perda_por_trade_olha_a_perna_e_nao_o_dia():
    """Numa cesta de 7 pernas o DIA pode caber no limite com uma perna
    sozinha estourando — e é ela que quebra a conta. A régua é por posição."""
    ch = {"id": "x", "start_balance": 10000,
          "rules": {"max_trade_loss_pct": 2}}          # limite: -200
    # dia fecha em -50 (bem dentro de qualquer trava diária), mas teve um
    # trade de -260 compensado pelos outros
    st = goals.evaluate(ch, _com_pior([("2026-08-17", -50.0, -260.0)]))
    c = _check(st, "max_trade_loss")
    assert c["ok"] is False
    # medidor em magnitude ("260,00 de 200,00"): o rótulo já diz que é perda
    assert c["current"] == 260.0 and c["need"] == 200.0
    assert st["status"] == "violado"


def test_perda_por_trade_dentro_do_limite_passa():
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_trade_loss_pct": 2}}
    st = goals.evaluate(ch, _com_pior([("2026-08-17", -400.0, -180.0)]))
    assert _check(st, "max_trade_loss")["ok"] is True


def test_sem_trade_no_periodo_nao_reprova_por_trade():
    """Conta nova não pode nascer violada."""
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_trade_loss_pct": 2}}
    st = goals.evaluate(ch, [])
    assert _check(st, "max_trade_loss")["ok"] is True
    assert st["status"] != "violado"


def test_pior_trade_e_o_pior_de_TODOS_os_dias():
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_trade_loss_pct": 2}}
    st = goals.evaluate(ch, _com_pior([
        ("2026-08-17", 100.0, -50.0),
        ("2026-08-18", 100.0, -240.0),      # o que quebra
        ("2026-08-19", 100.0, -30.0),
    ]))
    assert _check(st, "max_trade_loss")["current"] == 240.0
    assert _check(st, "max_trade_loss")["ok"] is False
    # quando a regra quebra, a nota tem que trazer o número que a quebrou
    assert "240,00" in _check(st, "max_trade_loss")["note"]
    assert "passou" in _check(st, "max_trade_loss")["note"]


def test_regra_por_trade_ausente_nao_vira_linha():
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_daily_loss_pct": 4}}
    st = goals.evaluate(ch, _com_pior([("2026-08-17", -50.0, -900.0)]))
    assert _check(st, "max_trade_loss") is None


def test_dia_manual_sem_pior_trade_nao_atrapalha():
    """Dia lançado à mão não tem trade — não pode zerar nem reprovar a régua."""
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_trade_loss_pct": 2}}
    dias = _com_pior([("2026-08-18", 100.0, -50.0)])
    dias.append({"date": "2026-08-17", "net": 125.87, "trades": 0, "manual": True})
    st = goals.evaluate(ch, dias)
    assert _check(st, "max_trade_loss")["current"] == 50.0
    assert _check(st, "max_trade_loss")["ok"] is True


# ---------------- preset Oracle instantâneo ----------------


def test_preset_oracle_bate_com_as_regras_da_mesa():
    """Estes números vêm da documentação pública da Upcomers. O teste existe
    para que mudá-los seja uma decisão, não um acidente de refactor."""
    p = next(x for x in goals_presets.PRESETS if x["preset_id"] == "upcomers_oracle_instant")
    r = p["rules"]
    assert p["goal"] == "payout"
    assert r["profit_target_pct"] is None        # instantâneo: já financiado
    assert r["min_trading_days"] == 5
    assert r["min_day_profit_pct"] == 0.5
    assert r["consistency_max_day_pct"] == 20
    assert r["max_daily_loss_pct"] == 4
    assert r["max_total_loss_pct"] == 5
    assert r["max_trade_loss_pct"] == 2
    assert r["drawdown_basis"] == "trailing"     # Dynamic Risk Shield
    assert p["tz_offset_h"] == 0                 # dia da mesa em UTC


def test_preset_oracle_trailing_aperta_depois_de_um_dia_bom():
    """O que pega desprevenido: no trailing, lucrar SOBE o piso. Depois de um
    dia de +1.000 a folga total não é maior — é a mesma, contra um piso mais
    alto. Com drawdown estático ela teria crescido."""
    p = next(x for x in goals_presets.PRESETS if x["preset_id"] == "upcomers_oracle_instant")
    ch = {"id": "o", "start_balance": 50000,
          "rules": {**p["rules"]}, "plan": p["plan"]}
    conta = {"account": {"equity": 51000.0, "balance": 51000.0, "profit": 0.0}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 1000.0, "trades": 5, "worst": -100.0}],
                        conta)
    # piso = pico(51.000) − 5% de 50.000 = 48.500 → folga 2.500 (e não 3.500)
    assert st["totals"]["dd_floor"] == 48500.0
    assert st["targets"]["dd_room_total"] == 2500.0

    estatico = {**ch, "rules": {**p["rules"], "drawdown_basis": "static"}}
    st2 = goals.evaluate(estatico, [{"date": "2026-08-17", "net": 1000.0, "trades": 5}], conta)
    assert st2["targets"]["dd_room_total"] == 3500.0


def test_preset_oracle_avisa_que_o_piso_do_trailing_e_estimado():
    """O app não vê o pico intradiário de dias passados, então a folga erra
    para o lado OTIMISTA. Isso tem que aparecer na tela."""
    p = next(x for x in goals_presets.PRESETS if x["preset_id"] == "upcomers_oracle_instant")
    ch = {"id": "o", "start_balance": 50000, "rules": {**p["rules"]}, "plan": p["plan"]}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 500.0, "trades": 3, "worst": -50.0}],
                        {"account": {"equity": 50500.0, "balance": 50500.0, "profit": 0.0}})
    assert "estimado" in _check(st, "max_total_loss")["note"]


def test_preset_oracle_trava_no_saldo_inicial_apos_5_por_cento():
    """Dynamic Risk Shield (5% trailing) trava no saldo inicial ($50k) após +5%."""
    p = next(x for x in goals_presets.PRESETS if x["preset_id"] == "upcomers_oracle_instant")
    ch = {"id": "o", "start_balance": 50000, "rules": {**p["rules"]}, "plan": p["plan"]}
    conta = {"account": {"equity": 53000.0, "balance": 53000.0, "profit": 0.0}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 3000.0, "trades": 5}], conta)
    assert st["totals"]["dd_floor"] == 50000.0
    assert st["totals"]["dd_locked"] is True
    assert st["targets"]["dd_room_total"] == 3000.0
    assert "travado" in _check(st, "max_total_loss")["note"]


# ---------------- saldo inicial descasado ----------------


def test_saldo_inicial_descasado_avisa_em_vez_de_acusar_quebra():
    """O preset traz 50k preenchido. Apontado para uma conta de 10k, o
    drawdown acusaria quebra que não existe — e mandar fechar posição por
    causa disso seria o pior conselho possível."""
    ch = {"id": "x", "start_balance": 50000,
          "rules": {"max_total_loss_pct": 5, "drawdown_basis": "trailing"}}
    conta = {"account": {"equity": 10087.5, "balance": 10000.0, "profit": 0.0}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 0.0, "trades": 1}], conta)
    c = _check(st, "config")
    assert c is not None and c["ok"] is False
    assert c["current"] == 50000.0 and c["need"] == 10000.0
    assert st["status"] == "config"          # e NÃO "violado"


def test_saldo_batendo_nao_gera_aviso():
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_total_loss_pct": 5}}
    conta = {"account": {"equity": 10200.0, "balance": 10200.0, "profit": 0.0}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 200.0, "trades": 1}], conta)
    assert _check(st, "config") is None
    assert st["status"] != "config"


def test_lucro_acumulado_nao_conta_como_descasamento():
    """Conta que subiu de 10k para 11k continua sendo o mesmo desafio: o que
    se compara é o saldo MENOS o lucro do período."""
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_total_loss_pct": 5}}
    conta = {"account": {"equity": 11000.0, "balance": 11000.0, "profit": 0.0}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 1000.0, "trades": 4}], conta)
    assert _check(st, "config") is None


def test_sem_conta_lida_nao_acusa_descasamento():
    """Terminal offline não é desafio mal configurado."""
    ch = {"id": "x", "start_balance": 50000, "rules": {"max_total_loss_pct": 5}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 10.0, "trades": 1}], None)
    assert _check(st, "config") is None


def test_notas_do_checklist_em_pt_br():
    """A nota é texto pronto vindo do backend, e o f-string do Python usa o
    formato inglês: saía "9,750.95" no meio de uma tela que escreve
    "9.750,95" em todo o resto."""
    ch = {"id": "x", "start_balance": 500000,
          "rules": {"min_total_profit_pct": 1, "min_trading_days": 5,
                    "min_day_profit_pct": 0.5}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 250.55, "trades": 1}])
    assert _check(st, "min_total")["note"] == "faltam 4.749,45"
    assert "2.500,00" in _check(st, "min_days")["note"]


# ---------------- medidores (o que a tela desenha) ----------------


def test_dias_validos_pedem_anel_segmentado():
    """São unidades CONTÁVEIS: um arco liso diria "40%" onde a pergunta é
    "faltam 3". `slots` é o que faz a tela desenhar fatias."""
    ch = {"id": "x", "start_balance": 10000,
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 60.0, "trades": 1},
                             {"date": "2026-08-18", "net": 80.0, "trades": 1},
                             {"date": "2026-08-19", "net": 10.0, "trades": 1}])
    c = _check(st, "min_days")
    assert c["slots"] == 5
    assert c["current"] == 2                      # o dia de 10,00 não conta
    assert c["frac"] == pytest.approx(0.4)
    assert c["kind"] == "progresso"


def test_progresso_e_consumo_sao_opostos():
    """Encher é BOM no lucro e RUIM no drawdown. Sem `kind`, a tela teria de
    adivinhar pelo id — e quebraria na primeira regra nova."""
    ch = {"id": "x", "start_balance": 10000,
          "rules": {"min_total_profit_pct": 1, "max_daily_loss_pct": 4}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 50.0, "trades": 1}],
                        {"account": {"equity": 10050.0, "balance": 10050.0, "profit": 0.0}},
                        "2026-08-17")
    assert _check(st, "min_total")["kind"] == "progresso"
    assert _check(st, "max_daily_loss")["kind"] == "consumo"


def test_medidor_de_drawdown_mostra_consumo_e_nao_folga():
    """Toda regra de consumo se lê igual, "X de Y". A folga (o número de
    operar) fica na faixa "hoje", que é onde ela é usada."""
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_daily_loss_pct": 4}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": -100.0, "trades": 2}],
                        {"account": {"equity": 9900.0, "balance": 9900.0, "profit": 0.0}},
                        "2026-08-17")
    c = _check(st, "max_daily_loss")
    assert c["current"] == 100.0 and c["need"] == 400.0      # usado de limite
    assert c["frac"] == pytest.approx(0.25)
    assert "folga 300,00" in c["note"]
    assert st["targets"]["dd_room_today"] == 300.0


def test_fracao_e_grampeada_entre_0_e_1():
    """Lucro do dobro do alvo não pode desenhar duas voltas no anel."""
    ch = {"id": "x", "start_balance": 10000, "rules": {"min_total_profit_pct": 1}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 900.0, "trades": 1}])
    assert _check(st, "min_total")["frac"] == 1.0


def test_regra_sem_medidor_possivel_vem_com_frac_nulo():
    """Saldo descasado é cadastro, não progresso: não tem barra a encher."""
    ch = {"id": "x", "start_balance": 50000, "rules": {"max_total_loss_pct": 5}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 0.0, "trades": 1}],
                        {"account": {"equity": 10000.0, "balance": 10000.0, "profit": 0.0}})
    assert _check(st, "config")["frac"] is None


def test_tom_avisa_antes_de_estourar():
    """Consumo acima de 75% fica amarelo enquanto ainda passa: o medidor tem
    que avisar ANTES da quebra, não junto com ela."""
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_daily_loss_pct": 4}}
    perto = goals.evaluate(ch, [{"date": "2026-08-17", "net": -340.0, "trades": 2}],
                           {"account": {"equity": 9660.0, "balance": 9660.0, "profit": 0.0}},
                           "2026-08-17")
    c = _check(perto, "max_daily_loss")
    assert c["ok"] is True and c["tone"] == "warn"

    tranquilo = goals.evaluate(ch, [{"date": "2026-08-17", "net": -40.0, "trades": 1}],
                               {"account": {"equity": 9960.0, "balance": 9960.0, "profit": 0.0}},
                               "2026-08-17")
    assert _check(tranquilo, "max_daily_loss")["tone"] == "up"


# ---------------- dia válido não precisa ser consecutivo ----------------


def test_dias_validos_contam_soltos():
    """A mesa conta quantos dias bateram a régua, não se vieram em sequência.
    Três dias válidos espalhados por duas semanas valem três."""
    ch = {"id": "x", "start_balance": 10000,
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5}}
    dias = [{"date": d, "net": n, "trades": 1} for d, n in [
        ("2026-08-03", 80.0),      # válido
        ("2026-08-04", -20.0),     # não
        ("2026-08-07", 90.0),      # válido
        ("2026-08-12", 10.0),      # não
        ("2026-08-14", 70.0),      # válido
    ]]
    st = goals.evaluate(ch, dias)
    assert st["totals"]["valid_days"] == 3
    assert _check(st, "min_days")["current"] == 3


def test_projecao_usa_o_ritmo_real_e_nao_pregoes_seguidos():
    """2 dias válidos em 10 de pregão = ritmo 0,2. Faltando 3, a data não é
    daqui a 3 pregões — é daqui a ~15. Prometer a data curta é o erro que
    faz o app dizer que dá para sacar numa semana que não dá."""
    ch = {"id": "x", "start_balance": 10000, "start_date": "2026-08-03",
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5},
          "plan": {"daily_target": 100}}
    dias = [{"date": "2026-08-03", "net": 80.0, "trades": 1},
            {"date": "2026-08-13", "net": 80.0, "trades": 1}]
    st = goals.evaluate(ch, dias, None, "2026-08-14")
    assert st["totals"]["valid_days"] == 2
    assert st["targets"]["days_left"] == 3
    # ritmo medido do início até hoje; a projeção estica na mesma proporção
    assert st["targets"]["pace"] is not None and st["targets"]["pace"] < 0.5
    assert st["targets"]["eta_days"] > st["targets"]["days_left"]


def test_sem_historico_a_projecao_assume_um_por_pregao_e_avisa():
    """Conta nova não tem ritmo a medir. O app usa a hipótese otimista e
    manda `pace: null` para a tela poder dizer que é hipótese."""
    ch = {"id": "x", "start_balance": 10000, "start_date": "2026-08-17",
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5},
          "plan": {"daily_target": 100}}
    st = goals.evaluate(ch, [])
    assert st["targets"]["pace"] is None
    assert st["targets"]["eta_days"] == st["targets"]["days_left"]


def test_ritmo_nunca_passa_de_um_por_pregao():
    """Dias lançados à mão num fim de semana não podem inventar um ritmo
    impossível e encurtar a projeção."""
    assert goals._ritmo(9, "2026-08-17", __import__("datetime").date(2026, 8, 18)) == 1.0


def test_dia_positivo_nao_gera_zero_negativo():
    """`-min(0.0, x)` devolvia -0.0 e a tela mostrava "-0,00" de perda num dia
    que fechou no azul."""
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_daily_loss_pct": 4}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 120.0, "trades": 2}],
                        {"account": {"equity": 10120.0, "balance": 10120.0, "profit": 0.0}},
                        "2026-08-17")
    c = _check(st, "max_daily_loss")
    assert c["current"] == 0.0
    assert str(c["current"])[0] != "-"
    assert c["frac"] == 0.0


def test_meta_em_andamento_nao_e_pintada_como_violacao():
    """"2 de 5 dias válidos" em vermelho diz "você quebrou" onde o certo é
    "ainda não terminou" — e esse é o estado NORMAL do desafio. Vermelho fica
    reservado para trava estourada."""
    ch = {"id": "x", "start_balance": 10000,
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5,
                    "min_total_profit_pct": 1, "max_daily_loss_pct": 4}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": 60.0, "trades": 1}],
                        {"account": {"equity": 10060.0, "balance": 10060.0, "profit": 0.0}},
                        "2026-08-17")
    assert _check(st, "min_days")["ok"] is False
    assert _check(st, "min_days")["tone"] == "accent"      # em andamento
    assert _check(st, "min_total")["tone"] == "accent"
    assert _check(st, "max_daily_loss")["tone"] == "up"    # trava intacta


def test_trava_estourada_continua_vermelha():
    ch = {"id": "x", "start_balance": 10000, "rules": {"max_daily_loss_pct": 4}}
    st = goals.evaluate(ch, [{"date": "2026-08-17", "net": -500.0, "trades": 3}],
                        {"account": {"equity": 9500.0, "balance": 9500.0, "profit": 0.0}},
                        "2026-08-17")
    assert _check(st, "max_daily_loss")["tone"] == "dn"


# ---------------- o recorte por data de início ----------------


def test_dia_anterior_ao_inicio_e_relatado_e_nao_sumido():
    """Era o caso real: 3 dias válidos no histórico, 2 na contagem. A causa
    não era fuso — era o `start_date` cortando um deles em silêncio. Um dia
    sumir sem explicação é indistinguível de bug."""
    ch = {"id": "x", "start_balance": 10000, "start_date": "2026-08-18",
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5}}
    dias = [{"date": "2026-08-17", "net": 80.0, "trades": 3},   # fora do recorte
            {"date": "2026-08-18", "net": 90.0, "trades": 3},
            {"date": "2026-08-19", "net": 70.0, "trades": 2}]
    st = goals.state(ch, dias)
    assert st["totals"]["valid_days"] == 2          # o recorte vale
    fora = st["excluded_before"]                    # mas ele SE ANUNCIA
    assert fora["days"] == 1
    assert fora["net"] == 80.0
    assert fora["first"] == "2026-08-17"
    assert fora["date"] == "2026-08-18"


def test_sem_data_de_inicio_conta_o_historico_inteiro():
    """Vazio = sem corte. É o default do formulário justamente para nada ser
    descartado sem o usuário ter pedido."""
    ch = {"id": "x", "start_balance": 10000, "start_date": "",
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5}}
    dias = [{"date": "2026-08-17", "net": 80.0, "trades": 3},
            {"date": "2026-08-18", "net": 90.0, "trades": 3},
            {"date": "2026-08-19", "net": 70.0, "trades": 2}]
    st = goals.state(ch, dias)
    assert st["totals"]["valid_days"] == 3
    assert st["excluded_before"] is None


def test_nada_cortado_nao_gera_aviso():
    ch = {"id": "x", "start_balance": 10000, "start_date": "2026-08-01",
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5}}
    st = goals.state(ch, [{"date": "2026-08-17", "net": 80.0, "trades": 3}])
    assert st["excluded_before"] is None


def test_dia_sem_trade_antes_do_inicio_nao_vira_aviso():
    """Só dia com operação conta como "ficou de fora"; linha vazia não é
    informação que o usuário precise conferir."""
    ch = {"id": "x", "start_balance": 10000, "start_date": "2026-08-18",
          "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5}}
    dias = [{"date": "2026-08-17", "net": 0.0, "trades": 0},
            {"date": "2026-08-18", "net": 90.0, "trades": 3}]
    assert goals.state(ch, dias)["excluded_before"] is None


def test_nota_do_pior_trade_diz_qual_foi_e_reparte_bruto_e_custo():
    """Um valor solto não dá para conferir.

    O líquido de um trade NÃO é o número da coluna de lucro do MT5 — comissão,
    swap e taxa já entraram (regra 6). Então procurar "-414,23" na plataforma e
    não achar é o esperado, e sem a repartição isso é indistinguível de bug.
    """
    ch = {"id": "x", "start_balance": 50000, "rules": {"max_trade_loss_pct": 2}}
    st = goals.evaluate(ch, [{
        "date": "2026-08-19", "net": -300.0, "trades": 7, "worst": -414.23,
        "worst_t": {"symbol": "EURJPY", "gross": -380.0, "cost": -34.23,
                    "net": -414.23, "time": 1786968000},
    }])
    nota = _check(st, "max_trade_loss")["note"]
    assert "414,23" in nota
    assert "EURJPY" in nota and "19/08" in nota
    assert "bruto -380,00" in nota and "custo -34,23" in nota


def test_pior_trade_sem_identidade_ainda_tem_nota():
    """Dia lançado à mão não tem trade nenhum — a nota não pode quebrar."""
    ch = {"id": "x", "start_balance": 50000, "rules": {"max_trade_loss_pct": 2}}
    st = goals.evaluate(ch, [{"date": "2026-08-19", "net": -300.0,
                              "trades": 3, "worst": -120.0}])
    assert _check(st, "max_trade_loss")["note"] == "pior trade -120,00"


def test_consistencia_diz_de_qual_total_o_melhor_dia_passa_a_caber():
    """A regra só fecha no fim: no começo ela SEMPRE aparece estourada (o
    primeiro dia bom é 100% do total). O que resolve é o acumulado crescer, e
    a nota tem que dizer a partir de quanto."""
    ch = {"id": "x", "start_balance": 50000,
          "rules": {"consistency_max_day_pct": 20}}
    st = goals.evaluate(ch, dias(311.64, 200.0, 311.80, ini="2026-08-17"))
    c = _check(st, "consistency")
    assert c["ok"] is False
    # melhor dia 311,80 -> cabe quando o total chegar a 311,80 / 0,20 = 1.559,00
    assert "311,80" in c["note"] and "1.559,00" in c["note"]
    # o miolo do anel é desenhado com `current` (o % da regra), não com o
    # consumo: a tela mostra 37,8%, não 189%
    assert c["unit"] == "pct" and c["current"] == round(311.80 / 823.44 * 100, 1)
