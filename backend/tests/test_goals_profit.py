"""Meta de lucro por calendário (goal="profit") — a conta de corretora.

Não é mesa: não há regra reprovando nada. Há um alvo, um horizonte, e a
mesma pergunta em quatro escalas — dia, semana, mês, alvo. O que este arquivo
protege é a aritmética disso, que é onde um erro passa despercebido: número
errado e número certo têm exatamente a mesma cara na tela.
"""
from datetime import date, timedelta

import pytest

from app.goals import evaluate, normalize, plano_lucro


def _ch(**kw):
    base = {
        "id": "hantec", "label": "Hantec 100k", "firm": "Hantec", "goal": "profit",
        "start_balance": 10000, "start_date": "2026-08-03",     # segunda-feira
        "target": {"amount": 100000, "basis": "profit", "months": 2,
                   "days_per_week": 5, "pace_mode": "linear"},
        "plan": {"daily_target": 0, "rr": 2},
    }
    alvo = kw.pop("target", None)
    if alvo:
        base["target"] = {**base["target"], **alvo}
    return normalize({**base, **kw})


def _dias(nets, ini="2026-08-03"):
    """Uma linha por dia útil a partir de `ini`."""
    d = date.fromisoformat(ini)
    out = []
    for net in nets:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        out.append({"date": d.isoformat(), "net": net, "trades": 1})
        d += timedelta(days=1)
    return out


def _plano(ch, dias=(), hoje="2026-08-03"):
    return plano_lucro(ch, list(dias), None, hoje)


# ---- horizonte e meta do dia ----

def test_meta_do_dia_e_o_alvo_dividido_pelos_pregoes_do_horizonte():
    p = _plano(_ch())
    assert p["ok"] and p["start"] == "2026-08-03" and p["end"] == "2026-10-03"
    assert p["days_total"] == _uteis()
    assert p["day_target"] == pytest.approx(100000 / p["days_total"], abs=0.01)
    assert p["week_target"] == pytest.approx(p["day_target"] * 5, abs=0.02)
    # mês = 52/12 semanas, não "4 semanas": 4 subestima em ~8%
    assert p["month_target"] == pytest.approx(p["week_target"] * 52 / 12, abs=0.05)


def _uteis(ini="2026-08-03", fim="2026-10-03"):
    d, n = date.fromisoformat(ini), 0
    while d <= date.fromisoformat(fim):
        if d.weekday() < 5:
            n += 1
        d += timedelta(days=1)
    return n


def test_quatro_dias_por_semana_concentra_a_meta_em_menos_dias():
    p = _plano(_ch(target={"days_per_week": 4}))
    assert p["days_total"] == round(_uteis() * 4 / 5)
    assert p["day_target"] > _plano(_ch())["day_target"]
    assert p["week_target"] == pytest.approx(p["day_target"] * 4, abs=0.02)


def test_data_alvo_explicita_manda_no_horizonte():
    p = _plano(_ch(target={"end_date": "2026-09-01", "months": 6}))
    assert p["end"] == "2026-09-01" and p["end_from"] == ""


def test_sem_horizonte_a_meta_por_dia_define_a_data():
    """Preencher só "quero 500 por dia" também é um plano."""
    ch = _ch(target={"months": None}, plan={"daily_target": 500, "rr": 2})
    p = _plano(ch)
    assert p["ok"] and p["end_from"] == "ritmo"
    assert p["day_target"] == pytest.approx(500, abs=0.01)   # exato: 200 pregões


def test_alvo_sem_nada_diz_o_que_falta_em_vez_de_sumir():
    p = _plano(_ch(target={"months": None}))
    assert p["ok"] is False and "horizonte" in p["why"]
    p2 = _plano(_ch(target={"amount": None}))
    assert p2["ok"] is False and "alvo" in p2["why"]


# ---- base do alvo: lucro acumulado x saldo final ----

def test_base_saldo_desconta_o_que_a_conta_ja_tem():
    p = _plano(_ch(target={"basis": "balance"}))          # chegar a 100k tendo 10k
    assert p["target_profit"] == 90000 and p["target_balance"] == 100000
    assert p["day_target"] == pytest.approx(90000 / p["days_total"], abs=0.01)


def test_base_lucro_soma_ao_saldo():
    p = _plano(_ch())                                      # 100k de LUCRO
    assert p["target_profit"] == 100000 and p["target_balance"] == 110000


def test_alvo_de_saldo_ja_alcancado_e_configuracao_nao_vitoria():
    p = _plano(_ch(start_balance=200000, target={"basis": "balance"}))
    assert p["ok"] is False and "saldo inicial" in p["why"]


# ---- ritmo composto ----

def test_composto_fecha_exatamente_no_alvo():
    """(1+r)^N aplicado ao saldo inicial tem que dar o saldo alvo."""
    p = _plano(_ch(target={"basis": "balance", "pace_mode": "compound"}))
    r = p["rate_pct"] / 100
    assert 10000 * (1 + r) ** p["days_total"] == pytest.approx(100000, rel=1e-4)


def test_composto_cresce_com_a_conta():
    """A meta em dinheiro de hoje sai do saldo de HOJE, não do inicial."""
    ch = _ch(target={"basis": "balance", "pace_mode": "compound"})
    p0 = plano_lucro(ch, [], None, "2026-08-03")
    conta = {"account": {"balance": 20000.0}}
    p1 = plano_lucro(ch, [], conta, "2026-08-03")
    assert p1["day_target"] == pytest.approx(p0["day_target"] * 2, abs=0.02)


def test_composto_sem_saldo_inicial_cai_no_linear():
    """Sem base não há composição — e dividir por zero seria pior."""
    p = _plano(_ch(start_balance=0, target={"pace_mode": "compound"}))
    assert p["pace_mode"] == "linear" and p["rate_pct"] is None


# ---- onde eu deveria estar x onde eu estou ----

def test_planejado_ate_hoje_e_adiantamento():
    ch = _ch()
    dia = 100000 / _uteis()
    p = _plano(ch, _dias([dia] * 5), hoje="2026-08-07")
    assert p["planned_to_date"] == pytest.approx(dia * 5, abs=0.05)
    assert p["ahead"] == pytest.approx(0, abs=0.05)
    assert abs(p["ahead_days"]) < 0.01


def test_atraso_sai_em_dinheiro_e_em_dias_de_meta():
    dia = 100000 / _uteis()
    p = _plano(_ch(), _dias([0] * 5), hoje="2026-08-07")
    assert p["ahead"] == pytest.approx(-dia * 5, abs=0.05)
    assert p["ahead_days"] == pytest.approx(-5, abs=0.01)


def test_o_que_falta_por_dia_sobe_quando_atrasa():
    """A segunda leitura do prazo: o plano é um, a realidade é outra."""
    ch = _ch()
    zerado = _plano(ch, _dias([0] * 10), hoje="2026-08-14")
    assert zerado["needed_per_day"] > zerado["day_target"]
    adiantado = _plano(ch, _dias([5000] * 10), hoje="2026-08-14")
    assert adiantado["needed_per_day"] < adiantado["day_target"]


def test_alvo_batido_zera_o_que_falta():
    p = _plano(_ch(), _dias([100000]), hoje="2026-08-03")
    assert p["remaining"] == 0 and p["needed_per_day"] == 0
    assert p["eta_date"] == "2026-08-03"


# ---- semanas, meses e calendário ----

def test_semana_e_mes_somam_os_dias_e_trazem_a_cota_do_periodo():
    p = _plano(_ch(), _dias([1000] * 5), hoje="2026-08-07")   # seg..sex
    assert p["week"]["net"] == 5000
    assert p["week"]["target"] == pytest.approx(100000 / _uteis() * 5, abs=0.05)
    assert p["week"]["ok"] is False                            # 5000 < ~11.1k
    assert p["month"]["net"] == 5000 and p["month"]["key"] == "2026-08"


def test_a_soma_das_cotas_do_calendario_e_o_alvo():
    """Nenhum centavo do alvo pode sumir na divisão por dia."""
    for modo in ("linear", "compound"):
        p = _plano(_ch(target={"basis": "balance", "pace_mode": modo}))
        assert sum(c["target"] for c in p["calendar"]) == pytest.approx(90000, abs=1.0)


def test_calendario_cobre_o_horizonte_e_marca_o_futuro():
    p = _plano(_ch(), _dias([3000, -500]), hoje="2026-08-04")
    assert len(p["calendar"]) == _uteis()
    assert [c["net"] for c in p["calendar"][:3]] == [3000, -500, None]
    assert p["calendar"][0]["ok"] is True and p["calendar"][1]["ok"] is False
    assert p["calendar"][0]["future"] is False and p["calendar"][-1]["future"] is True
    assert p["calendar"][2]["traded"] is False


# ---- integração com o evaluate (checks, status, targets) ----

def test_evaluate_monta_os_tres_medidores_do_plano():
    st = evaluate(_ch(), _dias([1000] * 5), None, "2026-08-07")
    assert [c["id"] for c in st["checks"]] == ["profit_goal", "pace", "horizon"]
    assert st["plan"]["ok"] is True
    assert st["targets"]["day_target"] == pytest.approx(100000 / _uteis(), abs=0.01)
    assert st["targets"]["day_cap"] is None          # conta própria não tem teto
    assert st["status"] == "ok"


def test_status_liberado_quando_o_alvo_e_batido():
    st = evaluate(_ch(), _dias([100000]), None, "2026-08-03")
    assert st["status"] == "liberado" and st["progress"] == 1.0


def test_atraso_de_mais_de_uma_semana_vira_atencao():
    st = evaluate(_ch(), _dias([0] * 10), None, "2026-08-14")
    assert st["status"] == "atencao"


def test_progresso_do_plano_e_dinheiro_nao_regras_cumpridas():
    st = evaluate(_ch(), _dias([25000]), None, "2026-08-03")
    assert st["progress"] == 0.25


def test_travas_de_perda_continuam_valendo_se_configuradas():
    """Na corretora não há mesa, mas perder demais continua sendo ruim."""
    ch = _ch(rules={"max_total_loss_pct": 10})            # 1.000 de 10k
    st = evaluate(ch, _dias([-1500]), None, "2026-08-03")
    quebra = next(c for c in st["checks"] if c["id"] == "max_total_loss")
    assert quebra["ok"] is False and st["status"] == "violado"


def test_desafio_de_mesa_nao_ganha_plano_nenhum():
    """O caminho da mesa não pode mudar: `plan` é None e os checks são os dela."""
    mesa = normalize({"id": "m", "label": "Mesa", "goal": "payout",
                      "start_balance": 50000, "start_date": "2026-08-03",
                      "rules": {"min_total_profit_pct": 1.0, "min_trading_days": 5,
                                "min_day_profit_pct": 0.5}})
    st = evaluate(mesa, _dias([300] * 5), None, "2026-08-07")
    assert st["plan"] is None
    assert [c["id"] for c in st["checks"]] == ["min_total", "min_days"]


def test_plano_mal_configurado_avisa_no_checklist():
    st = evaluate(_ch(target={"months": None}), [], None, "2026-08-03")
    cfg = next(c for c in st["checks"] if c["id"] == "plan_config")
    assert cfg["ok"] is False and "horizonte" in cfg["note"]


def test_semana_em_curso_so_e_cobrada_pelo_que_ja_passou():
    """Segunda-feira não pode nascer reprovada por não ter a semana inteira."""
    p = _plano(_ch(), _dias([3000]), hoje="2026-08-03")     # só a segunda
    w = p["week"]
    dia = 100000 / _uteis()
    assert w["partial"] is True
    assert w["target"] == pytest.approx(dia * 5, abs=0.05)      # a semana toda
    assert w["target_to_date"] == pytest.approx(dia, abs=0.05)  # só a segunda
    assert w["ok"] is True                                      # 3000 > ~2.2k
    # e a semana FECHADA volta a ser cobrada inteira
    p2 = _plano(_ch(), _dias([3000]), hoje="2026-08-07")
    assert p2["week"]["partial"] is False and p2["week"]["ok"] is False
