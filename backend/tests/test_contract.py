"""Contrato dos mocks: mesma forma que os exporters MQL escrevem.

Se um exporter mudou, o mock correspondente (e o CLAUDE.md) mudam junto —
estes testes seguram esse acordo.
"""
import json
from pathlib import Path

MOCK = Path(__file__).resolve().parent.parent / "mock"
CCYS = {"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"}


def _load(name):
    return json.loads((MOCK / name).read_text(encoding="utf-8"))


def test_css_hist_consistente():
    css = _load("css_state.json")
    assert css["tfs"], "css sem tfs"
    for blk in css["tfs"]:
        assert set(blk["vals"]) == CCYS
        hist = blk["hist"]
        n = len(hist["t"])
        assert n >= 2
        assert set(hist["vals"]) == CCYS
        for c, serie in hist["vals"].items():
            assert len(serie) == n, f"{blk['tf']}/{c}: hist com tamanho errado"
            # último ponto do hist = valor atual do painel (barra fechada)
            assert serie[-1] == round(blk["vals"][c], 3)
        assert hist["t"] == sorted(hist["t"]), f"{blk['tf']}: tempos fora de ordem"


def test_ifm_metrics_completo():
    m = _load("ifm_state.json")["metrics"]
    assert set(m["thr"]) == {"zs", "zvel", "cesta"}
    assert set(m["by_ccy"]) == CCYS
    for g in m["by_ccy"].values():
        assert {"zmov", "zhist", "consumo", "score", "rank_h1",
                "cesta_tot", "leader"} <= set(g)
    assert [b["tf"] for b in m["tfs"]] == ["M5", "M15", "M30", "H1", "H4", "D1"]
    for blk in m["tfs"]:
        assert set(blk["rows"]) == CCYS
        for r in blk["rows"].values():
            assert {"s", "zs", "vel", "zvel", "acel", "cesta", "mtf",
                    "veto", "cand", "alerta"} <= set(r)
    assert sum(1 for g in m["by_ccy"].values() if g["leader"]) == 1
    ranks = sorted(g["rank_h1"] for g in m["by_ccy"].values())
    assert ranks == list(range(1, 9))


def test_history_mock_forma_do_exporter():
    """history_state.json: a forma que o AccountExport escreve.

    Todo deal leva as quatro pontas do dinheiro separadas (profit, commission,
    swap, fee) — quem soma é o backend, porque o Reports precisa mostrar custo
    como linha própria. E `kind` cobre todo tipo de deal, não só compra/venda:
    era justamente o filtro de BUY/SELL que fazia a comissão avulsa sumir.
    """
    h = _load("history_state.json")
    assert {"ts", "days", "from", "deals_total", "complete", "deals"} <= set(h)
    assert h["deals_total"] == len(h["deals"])
    campos = {"ticket", "position", "symbol", "kind", "entry", "volume",
              "price", "profit", "commission", "swap", "fee", "time"}
    for d in h["deals"]:
        assert campos <= set(d), f"deal {d.get('ticket')} incompleto"
    kinds = {d["kind"] for d in h["deals"]}
    assert {"buy", "sell", "balance", "commission"} <= kinds, "mock sem variedade de kind"
    # deal de trade tem posição e entry; o resto não precisa
    for d in h["deals"]:
        if d["kind"] in ("buy", "sell"):
            assert d["position"] and d["entry"] in ("in", "out", "inout", "out_by")
    assert h["deals"] == sorted(h["deals"], key=lambda d: (d["time"], d["ticket"]))


def test_history_mock_fecha_com_o_saldo_do_mock():
    """A conferência do §4.2 tem que fechar no mock — senão o dev vê um alarme
    falso toda vez que abre o app em MOCK=1."""
    h = _load("history_state.json")
    soma = sum(d["profit"] + d["commission"] + d["swap"] + d["fee"] for d in h["deals"])
    assert round(soma, 2) == 10000.00, "mock não bate com o balance de _mock_account"


def test_cabecalho_comum_tem_as_tres_pontas_do_relogio():
    """`SE_Head`: ts (último tick), ts_gmt (UTC) e ts_srv (hora do servidor
    calculada). O ts_srv é o que sobrevive ao mercado fechado — sem ele o fuso
    sai do `ts`, que congela, e todo horário do app anda junto com o erro.
    """
    for nome in ("css_state.json", "ifm_state.json", "atr_state.json",
                 "history_state.json"):
        h = _load(nome)
        assert {"ts", "ts_local", "ts_gmt", "ts_srv"} <= set(h), nome
        off = h["ts_srv"] - h["ts_gmt"]
        assert abs(off) <= 9 * 3600 and off % 1800 == 0, f"{nome}: offset irreal"
