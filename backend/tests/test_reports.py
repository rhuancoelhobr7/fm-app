"""Reports: agregação do histórico.

Foco dos casos: as bordas que produzem número errado com cara de certo —
sem perdas, sem trades, trade zerado, custo que come o lucro bruto.
"""
from datetime import datetime, timezone

import pytest

from app import reports
from app.reports import build, by_basket, by_day, by_duration, by_hour, equity_curve, kpis

DIA = 86400
# 2026-08-17, segunda-feira, 12:00 UTC (conferido: weekday()==0).
SEG = 1786968000


def trade(net, *, gross=None, sym="EURUSD", side="buy", t=SEG, dur=3600, aberto=False):
    g = net if gross is None else gross
    return {
        "position": int(t) % 100000, "symbol": sym, "type": side, "volume": 0.10,
        "open_time": t, "close_time": None if aberto else t + dur,
        "duration_s": None if aberto else dur,
        "open_price": 1.0, "close_price": 1.01,
        "gross": g, "commission": round(net - g, 2), "swap": 0.0, "fee": 0.0,
        "cost": round(net - g, 2), "net": net, "pips": 10.0, "open": aberto,
    }


def hist(trades, loose=(), cash=(), complete=True):
    return {"ok": True, "complete": complete, "trades": list(trades),
            "loose": list(loose), "cash": list(cash)}


# ---------------- KPIs ----------------


def test_bruto_mais_custo_mais_avulso_fecha_em_todo_bloco():
    """A identidade que faz as telas concordarem: `net = gross + cost + loose`.

    O `cost` já somou o avulso escondido dentro dele. Com isso, `gross + cost`
    dava `net_total` enquanto o campo chamado `net` era OUTRO número — três
    campos com cara de trio (bruto, custo, líquido) que não fechavam entre si,
    e a mesma palavra "custo" significando coisas diferentes no cabeçalho e na
    tabela. Aqui o invariante é conferido no KPI e em cada linha de dia.
    """
    ts = [trade(10.0, gross=10.6), trade(-2.0, gross=-1.4)]
    avulso = [{"ticket": 1, "kind": "commission", "amount": -4.20, "time": SEG},
              {"ticket": 2, "kind": "swap", "amount": -0.80, "time": SEG + DIA}]
    k = kpis(ts, avulso, [])

    # o custo é SÓ o das pernas; o avulso tem campo próprio
    assert k["cost"] == round(sum(t["cost"] for t in ts), 2)
    assert k["loose"] == -5.0
    # e os dois totais se explicam, cada um pela sua soma
    assert k["net"] == round(k["gross"] + k["cost"], 2)
    assert k["net_total"] == round(k["gross"] + k["cost"] + k["loose"], 2)

    dias = by_day(ts, avulso, 0)
    for d in dias:
        assert d["net"] == round(d["gross"] + d["cost"] + d["loose"], 2), d["date"]
    # e a tabela de dias continua fechando com o número grande do cabeçalho
    assert round(sum(d["net"] for d in dias), 2) == k["net_total"]



def test_win_rate_e_no_liquido_nao_no_bruto():
    """Um trade de +0,40 bruto com 0,60 de comissão é PERDEDOR. Contá-lo como
    ganho inflaria o win rate justo nas operações que menos valem a pena."""
    k = kpis([trade(-0.20, gross=0.40), trade(10.0, gross=10.6)], [], [])
    assert k["wins"] == 1 and k["losses"] == 1
    assert k["win_rate"] == 50.0
    assert k["gross"] == 11.0            # no bruto, os dois pareceriam ganho
    assert k["net"] == 9.8


def test_profit_factor_sem_perda_nenhuma_e_indefinido():
    """Dividir por zero não é "muito bom", é indefinido. `None` faz a tela
    mostrar "—" em vez de um 999 inventado."""
    k = kpis([trade(10.0), trade(5.0)], [], [])
    assert k["profit_factor"] is None
    assert k["win_rate"] == 100.0


def test_periodo_vazio_nao_quebra():
    k = kpis([], [], [])
    assert k["trades"] == 0 and k["net"] == 0.0
    assert k["win_rate"] is None and k["expectancy"] is None
    assert k["best"] is None and k["recovery"] is None


def test_trade_zerado_fica_fora_do_denominador():
    """Zero a zero não é meia-vitória."""
    k = kpis([trade(10.0), trade(-10.0), trade(0.0)], [], [])
    assert k["zeros"] == 1
    assert k["win_rate"] == 50.0          # 1 de 2 decididos, não 1 de 3


def test_sequencias():
    nets = [1, 2, 3, -1, -2, 5, -1, -1, -1, 4]
    k = kpis([trade(float(n)) for n in nets], [], [])
    assert k["streak_win"] == 3
    assert k["streak_loss"] == 3


def test_avulso_entra_no_total_mas_nao_no_win_rate():
    """Custo avulso não tem "acerto" — mas saiu do saldo."""
    k = kpis([trade(10.0)], [{"amount": -4.20, "time": SEG}], [])
    assert k["net"] == 10.0               # métricas de trade
    assert k["net_total"] == 5.80         # o que o período rendeu de fato
    assert k["win_rate"] == 100.0


def test_drawdown_pico_a_vale():
    curva = [[1, 100.0], [2, 150.0], [3, 90.0], [4, 120.0], [5, 80.0]]
    dd = kpis([], [], curva)["max_dd"]
    assert dd["money"] == 70.0            # do pico 150 até 80
    assert dd["pct"] == pytest.approx(46.67, abs=0.01)


def test_curva_so_sobe_nao_tem_drawdown():
    k = kpis([trade(10.0)], [], [[1, 100.0], [2, 110.0]])
    assert k["max_dd"]["money"] == 0.0
    assert k["recovery"] is None          # sem susto, não há razão a calcular


# ---------------- curva de saldo ----------------


def test_curva_termina_no_saldo_atual():
    h = hist([trade(50.0, t=SEG), trade(-20.0, t=SEG + DIA)],
             cash=[{"amount": 1000.0, "time": SEG - DIA}])
    pts = equity_curve(h, balance=1030.0)
    assert pts[-1][1] == 1030.0
    assert [p[1] for p in pts] == [1000.0, 1050.0, 1030.0]


def test_curva_ancora_mesmo_com_historico_cortado():
    """Sem o começo da conta a soma não dá o saldo — deslocar é o que ancora
    a curva na realidade em vez de fazê-la nascer do zero no meio do mês."""
    pts = equity_curve(hist([trade(50.0)], complete=False), balance=5000.0)
    assert pts[-1][1] == 5000.0


def test_trade_aberto_entra_na_curva_so_com_o_custo():
    """A comissão de abertura já saiu do saldo; o resultado, não."""
    h = hist([trade(-0.30, gross=0.0, t=SEG, aberto=True)])
    pts = equity_curve(h, balance=None)
    assert len(pts) == 1 and pts[0][0] == SEG


def test_curva_vazia_nao_quebra():
    assert equity_curve(hist([]), balance=100.0) == []


# ---------------- por dia ----------------


def test_dia_soma_trades_e_avulso():
    linhas = by_day([trade(10.0, t=SEG), trade(-4.0, t=SEG + 60)],
                    [{"amount": -1.0, "time": SEG + 120}], 0)
    assert len(linhas) == 1
    d = linhas[0]
    assert d["trades"] == 2 and d["wins"] == 1 and d["losses"] == 1
    assert d["loose"] == -1.0
    assert d["net"] == 5.0
    assert d["best"] == 10.0 and d["worst"] == -4.0


def test_dia_usa_o_fechamento_e_respeita_o_fuso():
    """Trade que abre 23h e fecha 01h do dia seguinte conta no dia do
    fechamento; e o fuso da mesa pode jogá-lo para outro dia ainda."""
    t23 = SEG + 11 * 3600          # 23:00 UTC de segunda
    tr = trade(10.0, t=t23, dur=2 * 3600)     # fecha 01:00 de terça
    assert by_day([tr], [], 0)[0]["date"] == "2026-08-18"
    # mesa contando em UTC-3: o fechamento volta para segunda
    assert by_day([tr], [], -3 * 3600)[0]["date"] == "2026-08-17"


def test_dia_acumula_na_ordem():
    linhas = by_day([trade(10.0, t=SEG), trade(-30.0, t=SEG + DIA),
                     trade(5.0, t=SEG + 2 * DIA)], [], 0)
    assert [d["cum"] for d in linhas] == [10.0, -20.0, -15.0]


def test_trade_aberto_nao_entra_em_dia_nenhum():
    assert by_day([trade(0.0, aberto=True)], [], 0) == []


# ---------------- por cesta ----------------


def test_cesta_agrupa_por_dia_e_nao_pelo_periodo_inteiro():
    """Duas cestas de USD em dias diferentes são DUAS cestas. Rodando o
    agrupamento sobre o mês inteiro elas virariam uma só, e o "quantas
    cestas" perderia o sentido."""
    d1 = [trade(10.0, sym="USDCHF", side="sell", t=SEG),
          trade(8.0, sym="USDCAD", side="sell", t=SEG + 60)]
    d2 = [trade(-5.0, sym="USDCHF", side="sell", t=SEG + DIA),
          trade(-3.0, sym="USDJPY", side="sell", t=SEG + DIA + 60)]
    g = by_basket(d1 + d2, 0)
    usd = next(x for x in g if x["ccy"] == "USD" and x["dir"] == "sell")
    assert usd["n"] == 2                  # duas cestas, não uma
    assert usd["net"] == 10.0
    assert usd["wins"] == 1 and usd["win_rate"] == 50.0
    assert usd["pairs_avg"] == 2.0


# ---------------- horário e duração ----------------


def test_hora_usa_a_abertura():
    """É quando eu decidi entrar. A hora do fechamento costuma ser do alvo."""
    h = by_hour([trade(10.0, t=SEG, dur=6 * 3600)], 0)
    assert h["cells"][0]["dow"] == 0 and h["cells"][0]["hour"] == 12
    assert h["hours"][0]["hour"] == 12


def test_duracao_cai_na_faixa_certa():
    faixas = {f["label"]: f for f in by_duration([
        trade(1.0, dur=120), trade(1.0, dur=1200), trade(1.0, dur=3 * 3600),
        trade(1.0, dur=5 * DIA)])}
    assert faixas["< 5min"]["n"] == 1
    assert faixas["5–30min"]["n"] == 1
    assert faixas["30min–2h"]["n"] == 0
    assert faixas["2–8h"]["n"] == 1
    assert faixas["> 1 dia"]["n"] == 1


# ---------------- montagem ----------------


def test_build_recorta_o_periodo_mas_nao_a_curva():
    """A curva de saldo é reconstruída antes do corte: um saldo só faz sentido
    a partir do começo da conta."""
    h = hist([trade(50.0, t=SEG), trade(20.0, t=SEG + 30 * DIA)],
             cash=[{"amount": 1000.0, "time": SEG - DIA}])
    r = build(h, since=SEG + 20 * DIA, balance=1070.0)
    assert r["kpi"]["trades"] == 1        # só o trade recente
    assert r["kpi"]["net"] == 20.0
    assert r["equity"][-1][1] == 1070.0   # mas a curva termina no saldo real


def test_build_soma_dos_dias_bate_com_o_kpi():
    """Cabeçalho que não fecha com a tabela é o defeito que o painel Dia
    tinha — aqui não pode nascer de novo."""
    h = hist([trade(10.0, t=SEG), trade(-4.0, t=SEG + DIA)],
             loose=[{"amount": -1.5, "time": SEG + DIA}])
    r = build(h, balance=None)
    assert round(sum(d["net"] for d in r["days"]), 2) == r["kpi"]["net_total"]


def test_build_sem_historico():
    r = build({"ok": False, "trades": [], "loose": [], "cash": []}, balance=None)
    assert r["ok"] is False
    assert r["days"] == [] and r["baskets"] == [] and r["equity"] == []
    assert r["kpi"]["trades"] == 0


def test_api_reports_mock(monkeypatch):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    r = TestClient(app).get("/api/reports", params={"token": "tok-teste", "range": "30d"})
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] and j["complete"]
    assert j["kpi"]["trades"] == 13
    assert j["reconcile"]["ok"] is True
    assert round(sum(d["net"] for d in j["days"]), 2) == j["kpi"]["net_total"]
    assert j["equity"][-1][1] == j["balance"]


# ---------------- o dia é da MESA, não do broker ----------------

class TestFusoDoDia:
    """O timestamp do deal vem no relógio do SERVIDOR MT5 (UTC+2/+3), não em
    UTC. Tratar um como o outro fatia o dia no calendário do broker — e foi
    isso que fazia sumir um dia válido da contagem.
    """

    UTC3 = 3 * 3600

    def _trade(self, ts, net):
        return {"position": ts, "symbol": "EURUSD", "type": "buy", "volume": 0.1,
                "open_time": ts - 600, "close_time": ts, "duration_s": 600,
                "open_price": 1.0, "close_price": 1.0, "gross": net,
                "commission": 0.0, "swap": 0.0, "fee": 0.0, "cost": 0.0,
                "net": net, "pips": None, "open": False}

    def test_trade_do_fim_do_dia_utc_nao_escorrega_pro_dia_seguinte(self):
        """22:30 UTC de 17/08 marca 01:30 do servidor de 18/08. Sem corrigir,
        o lucro cai no dia errado e os DOIS dias ficam abaixo da régua."""
        # 2026-08-17 22:30 UTC == 2026-08-18 01:30 no servidor UTC+3
        utc_2230 = int(datetime(2026, 8, 17, 22, 30, tzinfo=timezone.utc).timestamp())
        ts_servidor = utc_2230 + self.UTC3

        # sem correção: cai em 18/08 (calendário do broker)
        assert reports.day_key(ts_servidor, 0) == "2026-08-18"
        # com a correção que o main.py aplica (tz da mesa − offset do servidor)
        assert reports.day_key(ts_servidor, 0 - self.UTC3) == "2026-08-17"

    def test_dia_partido_pelo_broker_volta_a_ser_um_so(self):
        """O caso real: 3 trades do mesmo dia UTC, um deles depois das 21h.
        No calendário do broker viram 2 dias; no da mesa, 1."""
        d17 = datetime(2026, 8, 17, tzinfo=timezone.utc)
        trades = [
            self._trade(int((d17.replace(hour=10)).timestamp()) + self.UTC3, 120.0),
            self._trade(int((d17.replace(hour=15)).timestamp()) + self.UTC3, 80.0),
            self._trade(int((d17.replace(hour=22)).timestamp()) + self.UTC3, 60.0),
        ]
        broker = reports.by_day(trades, [], 0)
        mesa = reports.by_day(trades, [], 0 - self.UTC3)

        assert len(broker) == 2                       # partido
        assert [d["date"] for d in mesa] == ["2026-08-17"]
        assert mesa[0]["net"] == 260.0                # inteiro de novo

    def test_o_dia_partido_reprovava_a_regua_de_dia_valido(self):
        """Régua de 250: inteiro passa, partido reprova nas duas metades. É
        literalmente "tenho 3 dias válidos e o app conta 2"."""
        from app import goals
        d17 = datetime(2026, 8, 17, tzinfo=timezone.utc)
        trades = [
            self._trade(int((d17.replace(hour=15)).timestamp()) + self.UTC3, 200.0),
            self._trade(int((d17.replace(hour=22)).timestamp()) + self.UTC3, 90.0),
        ]
        ch = {"id": "x", "start_balance": 50000,
              "rules": {"min_trading_days": 5, "min_day_profit_pct": 0.5}}  # 250

        partido = goals.state(ch, reports.by_day(trades, [], 0))
        inteiro = goals.state(ch, reports.by_day(trades, [], 0 - self.UTC3))

        assert partido["totals"]["valid_days"] == 0     # 200 e 90, nenhum chega
        assert inteiro["totals"]["valid_days"] == 1     # 290 passa


# ---------------- fronteira do dia: Reports e Metas têm que concordar -------


def _cliente_com_desafio(monkeypatch, tmp_path, tz_h):
    """App em mock, com UM desafio cadastrado no fuso `tz_h`."""
    import json as _json

    from fastapi.testclient import TestClient

    from app import goals
    from app.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    arq = tmp_path / "challenges.json"
    arq.write_text(_json.dumps({"challenges": [{
        "id": "d1", "label": "Mesa", "goal": "payout", "start_balance": 50000,
        "tz_offset_h": tz_h,
        "rules": {"min_total_profit_pct": 1.0, "min_trading_days": 5,
                  "min_day_profit_pct": 0.5, "consistency_max_day_pct": 20},
    }]}), encoding="utf-8")
    monkeypatch.setattr(goals, "_FILE", arq)
    return TestClient(app)


def test_a_meia_noite_escolhida_muda_TODAS_as_linhas_menos_o_total():
    """Por que o fuso do Reports não é detalhe de exibição.

    Dois trades encostados na virada: 22h e 01h UTC. Cortando em UTC eles são
    dois dias; cortando em UTC−3 são o MESMO dia. O total não muda um centavo
    — e é exatamente isso que faz o defeito passar despercebido: o cabeçalho
    fecha, o melhor dia não. Era esta a diferença entre o Reports (que cortava
    em UTC fixo) e o Metas (que corta no fuso do desafio).
    """
    # SEG é 2026-08-17 12:00 UTC — daí os deslocamentos ímpares
    d1 = SEG + 10 * 3600            # 2026-08-17 22:00 UTC
    d2 = SEG + 13 * 3600            # 2026-08-18 01:00 UTC
    ts = [trade(100.0, t=d1, dur=0), trade(40.0, t=d2, dur=0)]

    utc = {d["date"]: d["net"] for d in by_day(ts, [], 0)}
    menos3 = {d["date"]: d["net"] for d in by_day(ts, [], -3 * 3600)}

    assert len(utc) == 2 and len(menos3) == 1          # a virada mudou de lugar
    assert max(utc.values()) == 100.0                  # melhor dia: um em cada
    assert max(menos3.values()) == 140.0
    # e o dinheiro é o mesmo nos dois cortes — o total nunca acusa o problema
    assert round(sum(utc.values()), 2) == round(sum(menos3.values()), 2) == 140.0


@pytest.mark.parametrize("tz_h", [0, -3, 5.5])
def test_reports_e_metas_cortam_o_dia_no_mesmo_lugar(monkeypatch, tmp_path, tz_h):
    """Sem `?tz=`, o Reports segue o desafio da conta — como o Metas já fazia.

    (O que prova que a meia-noite IMPORTA é o teste acima; este prova que as
    duas telas escolhem a mesma.)
    """
    c = _cliente_com_desafio(monkeypatch, tmp_path, tz_h)
    p = {"token": "tok-teste"}

    rp = c.get("/api/reports", params={**p, "range": "tudo"}).json()
    st = c.get("/api/goals", params=p).json()["states"][0]

    assert rp["tz"] == int(tz_h * 3600)
    assert rp["tz_source"] == "challenge"

    dias_rp = {d["date"]: d["net"] for d in rp["days"]}
    dias_mt = {d["date"]: d["net"] for d in st["days"]}
    assert dias_rp == dias_mt

    # e o total continua o mesmo, corte onde cortar
    assert round(sum(dias_rp.values()), 2) == rp["kpi"]["net_total"]
    assert round(sum(dias_mt.values()), 2) == st["totals"]["profit"]


def test_tz_explicito_na_url_ainda_manda(monkeypatch, tmp_path):
    """O padrão é o desafio, mas quem pedir um fuso continua sendo atendido —
    é assim que se compara o mesmo período em dois calendários."""
    c = _cliente_com_desafio(monkeypatch, tmp_path, -3)
    r = c.get("/api/reports", params={"token": "tok-teste", "range": "tudo", "tz": 2}).json()
    assert r["tz"] == 7200
    assert r["tz_source"] == "query"


def test_sem_desafio_o_reports_corta_em_utc(monkeypatch, tmp_path):
    """Quem não cadastrou mesa nenhuma continua vendo o que sempre viu."""
    from fastapi.testclient import TestClient

    from app import goals
    from app.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    monkeypatch.setattr(goals, "_FILE", tmp_path / "nao-existe.json")
    r = TestClient(app).get("/api/reports", params={"token": "tok-teste"}).json()
    assert r["tz"] == 0 and r["tz_source"] == "utc"


def test_dia_carrega_a_identidade_do_pior_trade():
    """O pior trade do dia leva par, dia e a repartição bruto/custo — sem isso
    o número aparece na tela sem chance de conferência."""
    trades = [
        {"symbol": "EURUSD", "gross": 20.0, "cost": -2.0, "net": 18.0,
         "close_time": 1786968000, "open_time": 1786960000},
        {"symbol": "EURJPY", "gross": -380.0, "cost": -34.23, "net": -414.23,
         "close_time": 1786968100, "open_time": 1786960000},
    ]
    d = reports.by_day(trades, [], 0)[0]
    assert d["worst"] == -414.23
    assert d["worst_t"]["symbol"] == "EURJPY"
    assert d["worst_t"]["gross"] == -380.0 and d["worst_t"]["cost"] == -34.23


def test_by_day_retorna_cestas_e_pares_e_week_summary_agrega_semana(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app

    # 2026-08-17 = segunda-feira 12:00 UTC (1786968000); 2026-08-18 = terça-feira (+86400)
    trades = [
        {"symbol": "EURUSD", "type": "buy", "gross": 120.0, "cost": -4.0, "net": 116.0,
         "close_time": 1786968000, "open_time": 1786960000},
        {"symbol": "EURJPY", "type": "buy", "gross": 150.0, "cost": -5.0, "net": 145.0,
         "close_time": 1786968200, "open_time": 1786960000},
        {"symbol": "USDCHF", "type": "sell", "gross": -40.0, "cost": -2.0, "net": -42.0,
         "close_time": 1786968000 + 86400, "open_time": 1786960000 + 86400},
    ]
    dias = reports.by_day(trades, [], 0)
    assert dias[0]["symbols"] == 2
    assert dias[0]["baskets"][0]["ccy"] == "EUR"
    assert dias[0]["baskets"][0]["dir"] == "buy"
    assert dias[0]["baskets"][0]["pnl"] == 261.0
    assert {p["symbol"] for p in dias[0]["pairs"]} == {"EURUSD", "EURJPY"}

    wk = reports.week_summary(dias, "2026-08-18", floating=25.0, min_day=250.0)
    assert wk["start"] == "2026-08-17" and wk["end"] == "2026-08-21"
    assert wk["net"] == 219.0 and wk["floating"] == 25.0
    assert wk["trades"] == 3 and wk["wins"] == 2 and wk["losses"] == 1
    assert wk["valid_days"] == 1
    assert len(wk["days"]) == 5
    assert wk["days"][1]["is_today"] is True

    monkeypatch.setattr(settings, "api_token", "tok-teste")
    monkeypatch.setattr(settings, "mock", True)
    r = TestClient(app).get("/api/day", params={"token": "tok-teste"}).json()
    assert "week" in r and len(r["week"]["days"]) >= 5
