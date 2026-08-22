"""Histórico: pareamento de deals em trades, e os três baldes (§4 do ECOSSISTEMA).

O que estes testes seguram, em uma frase: **o líquido**. É ele que a mesa
conta, e errar aqui contamina Reports e Metas ao mesmo tempo.
"""
import json

import pytest

from app import history
from app.history import build, reconcile, totals


def deal(ticket, **kw):
    d = {"ticket": ticket, "position": 0, "symbol": "", "kind": "buy", "entry": "",
         "volume": 0.0, "price": 0.0, "profit": 0.0, "commission": 0.0,
         "swap": 0.0, "fee": 0.0, "time": ticket}
    d.update(kw)
    return d


def trade_deals(pos, sym="EURUSD", side="buy", vol=0.10, popen=1.0, pclose=1.01,
                gross=10.0, comm=-0.30, swap=0.0, t=1000, dur=600):
    other = "sell" if side == "buy" else "buy"
    return [
        deal(pos * 10, position=pos, symbol=sym, kind=side, entry="in",
             volume=vol, price=popen, commission=comm, time=t),
        deal(pos * 10 + 1, position=pos, symbol=sym, kind=other, entry="out",
             volume=vol, price=pclose, profit=gross, commission=comm,
             swap=swap, time=t + dur),
    ]


# ---------------- pareamento ----------------


def test_pareia_entrada_e_saida_num_trade():
    b = build(trade_deals(1, t=1000, dur=7200))
    assert len(b["trades"]) == 1
    t = b["trades"][0]
    assert t["open_time"] == 1000 and t["close_time"] == 8200
    assert t["duration_s"] == 7200
    assert t["open"] is False


def test_comissao_das_duas_pontas_entra_no_custo():
    """Muita corretora cobra na abertura E no fechamento. Sem o deal de
    entrada no export, metade da comissão sumiria."""
    b = build(trade_deals(1, gross=29.0, comm=-0.30, swap=-0.12))
    t = b["trades"][0]
    assert t["gross"] == 29.0
    assert t["commission"] == -0.60          # -0.30 na entrada + -0.30 na saída
    assert t["cost"] == -0.72
    assert t["net"] == 28.28


def test_posicao_aberta_fica_sem_fechamento():
    b = build([deal(10, position=1, symbol="EURUSD", kind="buy", entry="in",
                    volume=0.10, price=1.08, commission=-0.30, time=500)])
    t = b["trades"][0]
    assert t["open"] is True
    assert t["close_time"] is None and t["duration_s"] is None
    assert t["net"] == -0.30                 # já custou a comissão de abertura


def test_deal_de_saida_orfao_infere_a_direcao_invertida():
    """Histórico cortado: a abertura ficou fora do recorte. O deal de saída
    tem o sentido OPOSTO ao da posição — mesma regra do closed_today."""
    b = build([deal(11, position=1, symbol="EURUSD", kind="sell", entry="out",
                    volume=0.10, price=1.09, profit=20.0, time=900)])
    assert b["trades"][0]["type"] == "buy"


def test_varias_pernas_da_mesma_posicao_viram_um_trade_so():
    ds = [
        deal(10, position=1, symbol="EURUSD", kind="buy", entry="in",
             volume=0.10, price=1.0800, commission=-0.30, time=100),
        deal(11, position=1, symbol="EURUSD", kind="sell", entry="out",
             volume=0.05, price=1.0820, profit=10.0, commission=-0.15, time=200),
        deal(12, position=1, symbol="EURUSD", kind="sell", entry="out",
             volume=0.05, price=1.0840, profit=20.0, commission=-0.15, time=300),
    ]
    b = build(ds)
    assert len(b["trades"]) == 1
    t = b["trades"][0]
    assert t["gross"] == 30.0 and t["commission"] == -0.60
    assert t["close_time"] == 300
    assert t["close_price"] == 1.083         # média ponderada das duas saídas


# ---------------- os três baldes ----------------


def test_deposito_e_saque_nao_sao_resultado():
    b = build([deal(1, kind="balance", profit=10000.0, time=10),
               deal(2, kind="balance", profit=-500.0, time=20)])
    assert not b["trades"] and not b["loose"]
    assert [c["amount"] for c in b["cash"]] == [10000.0, -500.0]
    t = totals(b["trades"], b["cash"], b["loose"])
    assert t["net"] == 0.0                   # saque não é prejuízo
    assert t["cash"] == 9500.0


def test_comissao_avulsa_vira_loose_e_entra_no_liquido():
    """O deal que o app descartava: sem símbolo e sem posição."""
    ds = trade_deals(1, gross=100.0, comm=0.0)
    ds.append(deal(99, kind="commission", commission=-4.20, time=5000))
    b = build(ds)
    assert len(b["trades"]) == 1
    assert b["loose"] == [{"ticket": 99, "kind": "commission",
                           "amount": -4.20, "time": 5000}]
    t = totals(b["trades"], b["cash"], b["loose"])
    assert t["gross"] == 100.0
    # `cost` é o custo das PERNAS (aqui zero) e o avulso tem campo próprio.
    # A soma dos três é o líquido — é essa identidade que faz dois blocos da
    # mesma tela mostrarem "custo" com o mesmo sentido.
    assert t["cost"] == 0.0
    assert t["loose"] == -4.20
    assert t["net"] == 95.80
    assert t["net"] == round(t["gross"] + t["cost"] + t["loose"], 2)


def test_comissao_com_posicao_vai_pro_trade_mesmo_vindo_antes():
    """A ordem no arquivo não pode decidir a classificação: numa passada só,
    a comissão listada ANTES dos deals da posição cairia em `loose`."""
    ds = [deal(99, position=1, kind="commission", commission=-4.20, time=1)]
    ds += trade_deals(1, gross=100.0, comm=0.0, t=1000)
    b = build(ds)
    assert b["loose"] == []
    assert b["trades"][0]["commission"] == -4.20
    assert b["trades"][0]["net"] == 95.80


def test_tipo_desconhecido_nao_perde_o_dinheiro():
    """`other` é o balde de quem eu não previ. O dinheiro tem que continuar
    somando, senão a conferência acusaria uma diferença que é minha."""
    b = build([deal(7, kind="tributo_novo", profit=-12.0, time=10)])
    assert b["loose"][0]["kind"] == "tributo_novo"
    assert b["money"] == -12.0


def test_deal_sem_dinheiro_nao_polui_a_lista():
    b = build([deal(8, kind="correction", time=10)])
    assert b["loose"] == []


# ---------------- pips ----------------


@pytest.mark.parametrize("sym, side, popen, pclose, esperado", [
    ("EURUSD", "buy", 1.08000, 1.08290, 29.0),
    ("EURUSD", "sell", 1.08290, 1.08000, 29.0),      # vendido: cai = ganha
    ("USDJPY", "buy", 157.000, 157.290, 29.0),       # iene: pip é 0.01
])
def test_pips_dos_pares_g8(sym, side, popen, pclose, esperado):
    b = build(trade_deals(1, sym=sym, side=side, popen=popen, pclose=pclose))
    assert b["trades"][0]["pips"] == esperado


def test_sem_pips_fora_do_g8():
    """Ouro/cripto não têm convenção de pip aqui — melhor `None` que um
    número inventado."""
    b = build(trade_deals(1, sym="XAUUSD", popen=2400.0, pclose=2410.0))
    assert b["trades"][0]["pips"] is None


# ---------------- conferência ----------------


def test_conferencia_fecha():
    hist = {"ok": True, "complete": True, "money": 10024.08}
    r = reconcile(hist, 10024.08)
    assert r["ok"] is True and r["diff"] == 0.0


def test_conferencia_acusa_lancamento_que_falta():
    hist = {"ok": True, "complete": True, "money": 10024.08}
    r = reconcile(hist, 10030.00)
    assert r["ok"] is False
    assert r["diff"] == 5.92
    assert "não está lendo" in r["reason"]


def test_conferencia_nao_acusa_com_historico_cortado():
    """Recorte por dias/teto: falta o começo da conta. Acusar diferença aqui
    seria acusar uma que não existe."""
    hist = {"ok": True, "complete": False, "money": 500.0}
    r = reconcile(hist, 10000.0)
    assert r["ok"] is None and "incompleto" in r["reason"]


def test_conferencia_tolera_centavo():
    hist = {"ok": True, "complete": True, "money": 10000.00}
    assert reconcile(hist, 10000.02)["ok"] is True
    assert reconcile(hist, 10001.00)["ok"] is False


# ---------------- leitura do arquivo ----------------


def _limpa_cache():
    history._cache.clear()
    history._last_good.clear()


def test_arquivo_ausente_nao_quebra(tmp_path, monkeypatch):
    _limpa_cache()
    monkeypatch.setattr(history.settings, "mock", False)
    h = history.read_history(str(tmp_path), "x")
    assert h["ok"] is False and h["trades"] == []
    assert h["totals"]["net"] == 0.0


def test_json_corrompido_mantem_o_ultimo_bom(tmp_path, monkeypatch):
    _limpa_cache()
    monkeypatch.setattr(history.settings, "mock", False)
    f = tmp_path / "history_state.json"
    f.write_text(json.dumps({"complete": True, "deals_total": 2,
                             "deals": trade_deals(1, gross=50.0, comm=0.0)}))
    assert history.read_history(str(tmp_path), "x")["totals"]["net"] == 50.0

    f.write_text('{"deals": [{"tick')          # escrita parcial pega no meio
    h = history.read_history(str(tmp_path), "x")
    assert h["ok"] is True and h["totals"]["net"] == 50.0


def test_mock_traz_o_historico_pra_hoje(monkeypatch):
    """O arquivo é estático, mas um histórico ancorado no passado deixaria o
    Reports vazio em desenvolvimento."""
    import time as _t
    _limpa_cache()
    monkeypatch.setattr(history.settings, "mock", True)
    h = history.read_history()
    assert h["ok"] and h["complete"]
    ultimo = max(t["close_time"] or t["open_time"] for t in h["trades"])
    assert abs(ultimo - _t.time()) < 2 * 86400
