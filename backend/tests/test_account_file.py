"""Conta via account_state.json (serviço MQL5 AccountExport, Linux/Wine)."""
import json
import os
import time

import pytest

from app import day, mt5_client
from app.config import settings

PAYLOAD = {
    "ts": 1, "ts_local": 1, "connected": True,
    "account": {"login": 111, "server": "Srv", "currency": "USD",
                "balance": 5000.0, "equity": 5040.0, "margin": 100.0,
                "margin_free": 4940.0, "profit": 40.0, "leverage": 500},
    "positions": [{"ticket": 1, "symbol": "EURUSD", "type": "buy", "volume": 0.1,
                   "price_open": 1.1, "price_current": 1.101, "sl": 0, "tp": 0,
                   "profit": 10.0, "time": 1}],
    "closed_today": [{"ticket": 2, "symbol": "USDJPY", "type": "sell", "volume": 0.1,
                      "profit": 30.0, "time": 2}],
}


@pytest.fixture()
def acct_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "mt5_files_dir", str(tmp_path))
    monkeypatch.setattr(mt5_client, "mt5", None)
    return tmp_path


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def test_arquivo_fresco_conectado(acct_dir):
    _write(acct_dir / "account_state.json", PAYLOAD)
    acc = mt5_client.read_account()
    assert acc["connected"] is True
    assert acc["account"]["equity"] == 5040.0
    assert acc["positions"][0]["symbol"] == "EURUSD"
    assert acc["closed_today"][0]["profit"] == 30.0


def test_arquivo_velho_desconectado(acct_dir):
    p = acct_dir / "account_state.json"
    _write(p, PAYLOAD)
    old = time.time() - settings.stale_account - 10
    os.utime(p, (old, old))
    assert mt5_client.read_account()["connected"] is False


def test_sem_arquivo_desconectado(acct_dir):
    acc = mt5_client.read_account()
    assert acc["connected"] is False
    assert acc["positions"] == []


def test_corrompido_desconectado(acct_dir):
    (acct_dir / "account_state.json").write_text('{"connected": tru', encoding="utf-8")
    assert mt5_client.read_account()["connected"] is False


def test_day_usa_closed_today_do_arquivo(acct_dir):
    _write(acct_dir / "account_state.json", PAYLOAD)
    out = day.read_day(mt5_client.read_account())
    assert out["closed_total"] == pytest.approx(30.0)
    # USDJPY sell => cesta JPY comprada... perna: (USD,sell)/(JPY,buy) — 1 par
    assert out["baskets_closed"][0]["pnl"] == pytest.approx(30.0)
    assert out["baskets_open"][0] == {"ccy": "EUR", "dir": "buy", "pnl": 10.0, "pairs": 1}


# ---------------- offset do servidor e custo avulso ----------------


def _escreve(tmp_path, **extra):
    d = {"ts": 1786968000, "ts_local": 1786968000, "connected": True,
         "account": {"login": 1, "balance": 100.0}, "positions": []}
    d.update(extra)
    (tmp_path / "account_state.json").write_text(json.dumps(d), encoding="utf-8")
    return d


def test_offset_do_servidor_exato_quando_vem_ts_gmt(tmp_path, monkeypatch):
    """`ts_gmt` (TimeGMT no exporter) dá o offset sem estimativa."""
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    _escreve(tmp_path, ts=1786968000, ts_gmt=1786968000 - 3 * 3600)
    out = mt5_client._read_account_file(str(tmp_path))
    assert out["server_utc_offset"] == 3 * 3600


def test_offset_estimado_pela_idade_do_arquivo(tmp_path, monkeypatch):
    """Sem `ts_gmt` (exporter antigo), o offset sai de `ts` menos o mtime: o
    arquivo é reescrito a cada 1s, então os dois marcam o mesmo instante em
    relógios diferentes. É o que faz o conserto valer sem recompilar o MQL.
    """
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    agora = time.time()
    _escreve(tmp_path, ts=int(agora) + 2 * 3600)      # servidor em UTC+2
    os.utime(tmp_path / "account_state.json", (agora, agora))
    out = mt5_client._read_account_file(str(tmp_path))
    assert out["server_utc_offset"] == 2 * 3600


def test_offset_arredonda_pro_passo_de_meia_hora(tmp_path, monkeypatch):
    """A escrita não é instantânea; o passo de 30min absorve o erro."""
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    agora = time.time()
    _escreve(tmp_path, ts=int(agora) + 3 * 3600 + 40)   # 40s de folga
    os.utime(tmp_path / "account_state.json", (agora, agora))
    assert mt5_client._read_account_file(str(tmp_path))["server_utc_offset"] == 3 * 3600


def test_sem_ts_nao_inventa_offset(tmp_path, monkeypatch):
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    (tmp_path / "account_state.json").write_text(
        json.dumps({"connected": True, "account": {}, "positions": []}), encoding="utf-8")
    assert mt5_client._read_account_file(str(tmp_path))["server_utc_offset"] is None


def test_custo_avulso_chega_no_backend(tmp_path, monkeypatch):
    """A chave existia no exporter e no day.py, mas o leitor do arquivo não
    repassava — o conserto do custo do dia funcionava só em MOCK."""
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    custos = [{"ticket": 9, "kind": "commission", "symbol": "", "amount": -4.2, "time": 1}]
    _escreve(tmp_path, costs_today=custos)
    out = mt5_client._read_account_file(str(tmp_path))
    assert out["costs_today"] == custos


def test_dia_liquido_usa_o_custo_avulso_no_caminho_real(tmp_path, monkeypatch):
    """O de cima em ação: sem o repasse, `net_total` ignorava o custo."""
    from app import day
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    monkeypatch.setattr(day.settings, "mock", False)
    _escreve(tmp_path,
             closed_today=[{"ticket": 1, "symbol": "EURUSD", "type": "buy",
                            "volume": 0.1, "profit": 30.0, "time": 1}],
             costs_today=[{"ticket": 9, "kind": "commission", "symbol": "",
                           "amount": -4.2, "time": 2}])
    conta = mt5_client._read_account_file(str(tmp_path))
    d = day.read_day(conta, "x")
    assert d["closed_total"] == 30.0
    assert d["costs_total"] == -4.2
    assert d["net_total"] == 25.8


def test_offset_usa_ts_srv_com_o_mercado_fechado(tmp_path, monkeypatch):
    """`ts` (TimeCurrent) congela na hora do último tick; `ts_srv`
    (TimeTradeServer) não. Domingo de manhã o `ts` está ~40h atrasado — quem
    contasse com ele diria que o servidor está 37h ATRÁS do UTC, e o app
    carimbava a abertura do dia 16h adiantada.
    """
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    agora = int(time.time())
    _escreve(tmp_path,
             ts=agora - 40 * 3600 + 3 * 3600,     # último tick: sexta, no fecho
             ts_gmt=agora,
             ts_srv=agora + 3 * 3600)             # servidor UTC+3, andando
    assert mt5_client._read_account_file(str(tmp_path))["server_utc_offset"] == 3 * 3600


def test_offset_congelado_sem_ts_srv_vira_desconhecido(tmp_path, monkeypatch):
    """Exporter antigo + mercado fechado: melhor `None` (quem chama trata como
    0) do que um offset de -37h fatiando o dia em qualquer lugar."""
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    agora = int(time.time())
    _escreve(tmp_path, ts=agora - 40 * 3600 + 3 * 3600, ts_gmt=agora)
    assert mt5_client._read_account_file(str(tmp_path))["server_utc_offset"] is None


def test_offset_congelado_na_estimativa_pelo_mtime(tmp_path, monkeypatch):
    """Mesma trava no caminho sem `ts_gmt`: o mtime é real, o `ts` não anda."""
    monkeypatch.setattr(mt5_client.settings, "mock", False)
    agora = time.time()
    _escreve(tmp_path, ts=int(agora) - 40 * 3600 + 3 * 3600)
    os.utime(tmp_path / "account_state.json", (agora, agora))
    assert mt5_client._read_account_file(str(tmp_path))["server_utc_offset"] is None
