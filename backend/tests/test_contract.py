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
