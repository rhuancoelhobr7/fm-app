"""state_reader: JSON parcial/corrompido, arquivo ausente e staleness."""
import json
import os
import time

import pytest

from app import state_reader
from app.config import settings


@pytest.fixture()
def state_dir(tmp_path, monkeypatch):
    """Aponta o reader pra uma pasta temporária (modo real, não mock)."""
    monkeypatch.setattr(settings, "mock", False)
    monkeypatch.setattr(settings, "mt5_files_dir", str(tmp_path))
    state_reader._last_good.clear()
    return tmp_path


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


VALID_CSS = {"ts": 1, "box": 0.2, "scale_max": 1.0, "tfs": []}


def test_arquivo_valido(state_dir):
    _write(state_dir / "css_state.json", VALID_CSS)
    out = state_reader.read_state()
    css = out["sources"]["css"]
    assert css["ok"] is True
    assert css["stale"] is False
    assert css["data"]["box"] == 0.2


def test_arquivo_ausente_sem_historico(state_dir):
    out = state_reader.read_state()
    for key in ("css", "ifm", "atr"):
        entry = out["sources"][key]
        assert entry["ok"] is False
        assert entry["stale"] is True
        assert entry["data"] is None


def test_json_corrompido_sem_historico(state_dir):
    (state_dir / "css_state.json").write_text('{"ts": 1, "box":', encoding="utf-8")
    out = state_reader.read_state()
    assert out["sources"]["css"]["ok"] is False
    assert out["sources"]["css"]["data"] is None


def test_json_corrompido_mantem_ultimo_bom(state_dir):
    _write(state_dir / "css_state.json", VALID_CSS)
    state_reader.read_state()  # popula _last_good

    # simula escrita parcial pega no meio
    (state_dir / "css_state.json").write_text('{"ts": 2, "box"', encoding="utf-8")
    out = state_reader.read_state()
    css = out["sources"]["css"]
    assert css["ok"] is True
    assert css["data"] == VALID_CSS


def test_arquivo_sumiu_mantem_ultimo_bom_como_stale(state_dir):
    _write(state_dir / "css_state.json", VALID_CSS)
    state_reader.read_state()

    (state_dir / "css_state.json").unlink()
    out = state_reader.read_state()
    css = out["sources"]["css"]
    assert css["ok"] is True
    assert css["stale"] is True
    assert css["data"] == VALID_CSS


def test_staleness_por_idade(state_dir):
    _write(state_dir / "css_state.json", VALID_CSS)
    old = time.time() - settings.stale_css - 10
    os.utime(state_dir / "css_state.json", (old, old))

    out = state_reader.read_state()
    css = out["sources"]["css"]
    assert css["ok"] is True
    assert css["stale"] is True
    assert css["age_s"] > settings.stale_css


def test_mock_nunca_stale(monkeypatch):
    monkeypatch.setattr(settings, "mock", True)
    state_reader._last_good.clear()
    out = state_reader.read_state()
    assert out["mock"] is True
    for key in ("css", "ifm", "atr"):
        entry = out["sources"][key]
        assert entry["ok"] is True
        assert entry["stale"] is False
