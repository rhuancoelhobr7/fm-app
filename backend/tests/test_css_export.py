"""Export das linhas do CSS: recorte de período, t=0 e o que vai para a pasta.

O que este teste protege é o contrato que dói se quebrar: cada TF cobre um
pedaço diferente, e o export tem que DIZER isso (clipped / skipped) em vez de
entregar um recorte silencioso.
"""
import json

import pytest

from app import css_export
from app.config import settings


# ---- fixtures ----

def _block(tf, times, vals):
    n = len(times)
    return {
        "tf": tf,
        "good": 1,
        "vals": {c: (v[-1] if v else None) for c, v in vals.items()},
        "hist": {"t": times, "vals": {c: v + [None] * (n - len(v)) for c, v in vals.items()}},
    }


def _series(n, start=1_700_000_000, step=3600, value=0.1):
    return [start + i * step for i in range(n)], [value] * n


@pytest.fixture()
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "mt5_files_dir", str(tmp_path))
    monkeypatch.setattr(css_export, "EXPORTS_DIR", tmp_path / "exports")
    return tmp_path


# ---- slice_tf ----

def test_slice_descarta_barra_zerada_do_comeco():
    """W1/MN vêm com o começo zerado (1970); sem o corte a imagem vira reta."""
    t = [0, 0, 0, 1000, 2000, 3000]
    v = [0, 0, 0, 0.1, 0.2, 0.3]
    out = css_export.slice_tf(_block("W1", t, {"USD": v}), 0, 10_000, ["USD"])
    assert out is not None
    assert out["t"] == [1000.0, 2000.0, 3000.0]
    assert out["vals"]["USD"] == [0.1, 0.2, 0.3]
    assert out["dropped_zero"] == 3


def test_slice_respeita_o_periodo():
    t, v = _series(10)                      # 10 barras de 1h
    out = css_export.slice_tf(_block("H1", t, {"USD": v}), t[2], t[5], ["USD"])
    assert out["t"] == [float(x) for x in t[2:6]]
    assert len(out["vals"]["USD"]) == 4


def test_slice_marca_recorte_quando_a_serie_e_menor_que_o_pedido():
    t, v = _series(10)
    pedido_de, pedido_ate = t[0] - 86_400, t[-1] + 86_400
    out = css_export.slice_tf(_block("H1", t, {"USD": v}), pedido_de, pedido_ate, ["USD"])
    assert out["clipped"] is True
    assert out["covered"] == (float(t[0]), float(t[-1]))


def test_slice_sem_recorte_quando_o_pedido_cabe_na_serie():
    t, v = _series(10)
    out = css_export.slice_tf(_block("H1", t, {"USD": v}), t[0], t[-1], ["USD"])
    assert out["clipped"] is False


def test_slice_sem_barra_no_periodo_devolve_none():
    t, v = _series(10)
    # janela inteira antes da série
    assert css_export.slice_tf(_block("H1", t, {"USD": v}), t[0] - 10_000, t[0] - 5_000, ["USD"]) is None
    assert css_export.slice_tf(_block("H1", [], {"USD": []}), 0, 10, ["USD"]) is None
    assert css_export.slice_tf(_block("MN", [0, 0], {"USD": [0, 0]}), 0, 10, ["USD"]) is None


def test_slice_inclui_a_barra_que_cobre_o_inicio_da_janela():
    """O bug do MN: a barra de 01/10 cobre outubro inteiro e era descartada
    quando o período começava no dia 13 — sobrava 1 barra e o TF era pulado."""
    dia = 86_400
    inicio = 1_700_000_000
    t = [inicio, inicio + 31 * dia, inicio + 61 * dia]      # mensal
    v = [0.1, 0.2, 0.3]
    janela_de = inicio + 12 * dia                            # dia 13
    janela_ate = inicio + 62 * dia
    out = css_export.slice_tf(_block("MN", t, {"USD": v}), janela_de, janela_ate, ["USD"])
    assert out["t"] == [float(x) for x in t]
    assert out["vals"]["USD"] == [0.1, 0.2, 0.3]


def test_slice_usa_a_duracao_da_propria_barra_nao_o_menor_passo():
    """Regressão do MN: com um mês de 28 dias na série, o passo mínimo (28d)
    fazia a barra de 31 dias "acabar" 3 dias antes da hora e ela caía fora da
    janela — o TF saía com uma barra só."""
    dia = 86_400
    inicio = 1_700_000_000
    t = [inicio, inicio + 31 * dia, inicio + 59 * dia]   # jan(31) + fev(28)
    v = [0.1, 0.2, 0.3]
    janela_de = inicio + 30 * dia                        # 1 dia antes da 2ª barra
    out = css_export.slice_tf(_block("MN", t, {"USD": v}), janela_de,
                              inicio + 58 * dia, ["USD"])
    assert out is not None
    assert out["t"] == [float(t[0]), float(t[1])]


def test_slice_devolve_uma_barra_quando_so_uma_cobre_o_periodo():
    dia = 86_400
    inicio = 1_700_000_000
    t = [inicio, inicio + 31 * dia, inicio + 61 * dia]
    v = [0.1, 0.2, 0.3]
    out = css_export.slice_tf(_block("MN", t, {"USD": v}), inicio + 32 * dia, inicio + 40 * dia, ["USD"])
    assert out is not None
    assert out["t"] == [float(t[1])]


def test_slice_trata_buraco_na_serie_como_none():
    t, v = _series(5)
    v = [0.1, None, 0.3, 0.4, 0.5]
    out = css_export.slice_tf(_block("H1", t, {"USD": v}), t[0], t[-1], ["USD"])
    assert out["vals"]["USD"][1] is None
    assert out["vals"]["USD"][2] == 0.3


def test_slice_ignora_moeda_sem_serie():
    t, v = _series(5)
    out = css_export.slice_tf(_block("H1", t, {"USD": v}), t[0], t[-1], ["USD", "EUR"])
    assert out["vals"]["EUR"] == [None] * 5


# ---- export_css (precisa de Pillow para desenhar) ----

@pytest.fixture()
def pil():
    pytest.importorskip("PIL", reason="Pillow não instalado")


def _write_state(dir_, blocks, box=0.2):
    (dir_ / "css_state.json").write_text(json.dumps({
        "ts": 1_700_000_000, "box": box, "scale_max": 1.0, "tfs": blocks,
    }), encoding="utf-8")


def test_export_grava_pasta_por_tf_e_por_moeda(state_dir, pil):
    t, v = _series(50)
    _write_state(state_dir, [_block("H1", t, {"USD": v, "EUR": v})])
    out = css_export.export_css(str(state_dir), t[0], t[-1], ccys=["USD", "EUR"])

    pasta = css_export.EXPORTS_DIR / out["folder"]
    assert (pasta / "meta.json").is_file()
    assert (pasta / "index.html").is_file()
    assert (pasta / "H1" / "todas.png").is_file()
    assert (pasta / "H1" / "USD.png").is_file()
    assert (pasta / "H1" / "EUR.png").is_file()
    assert out["files"] == 3
    assert out["tfs"][0]["tf"] == "H1"
    assert out["tfs"][0]["bars"] == 50

    meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    assert meta["ccys"] == ["USD", "EUR"]
    assert meta["requested"]["from"] == t[0]
    assert len(meta["files"]) == 3


def test_export_pula_tf_sem_barra_no_periodo_e_avisa(state_dir, pil):
    t, v = _series(50)
    antigo = [x - 10_000_000 for x in t]          # fora da janela pedida
    _write_state(state_dir, [
        _block("H1", t, {"USD": v}),
        _block("D1", antigo, {"USD": v}),
    ])
    out = css_export.export_css(str(state_dir), t[0], t[-1], ccys=["USD"])
    assert [x["tf"] for x in out["tfs"]] == ["H1"]
    assert out["skipped"] == [{"tf": "D1", "why": "nenhuma barra cobre esse período"}]
    # e o motivo fica escrito na galeria, não só na resposta
    html = (css_export.EXPORTS_DIR / out["folder"] / "index.html").read_text(encoding="utf-8")
    assert "Não gerados" in html and "D1" in html


def test_export_respeita_os_tfs_escolhidos(state_dir, pil):
    t, v = _series(50)
    _write_state(state_dir, [_block("H1", t, {"USD": v}), _block("H4", t, {"USD": v})])
    out = css_export.export_css(str(state_dir), t[0], t[-1], ccys=["USD"], tfs=["H4"])
    assert [x["tf"] for x in out["tfs"]] == ["H4"]
    assert not (css_export.EXPORTS_DIR / out["folder"] / "H1").exists()


def test_export_nao_reaproveita_pasta_existente(state_dir, pil):
    t, v = _series(50)
    _write_state(state_dir, [_block("H1", t, {"USD": v})])
    a = css_export.export_css(str(state_dir), t[0], t[-1], ccys=["USD"])
    b = css_export.export_css(str(state_dir), t[0], t[-1], ccys=["USD"])
    assert a["folder"] != b["folder"]
    assert (css_export.EXPORTS_DIR / b["folder"]).is_dir()


def test_export_recusa_periodo_invertido(state_dir):
    with pytest.raises(css_export.ExportError):
        css_export.export_css(str(state_dir), 2000, 1000)


def test_export_recusa_moeda_invalida(state_dir):
    t, v = _series(5)
    _write_state(state_dir, [_block("H1", t, {"USD": v})])
    with pytest.raises(css_export.ExportError):
        css_export.export_css(str(state_dir), t[0], t[-1], ccys=["XXX"])


def test_export_sem_css_state_avisa(state_dir):
    with pytest.raises(css_export.ExportError, match="não encontrado"):
        css_export.export_css(str(state_dir), 1000, 2000)
