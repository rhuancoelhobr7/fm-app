"""Exporta as linhas do CSS (força por moeda) em PNG, uma pasta por período.

Por que existe: o gráfico do CSS só vive dentro do app. Para estudar o que
aconteceu num período (ou levar para outra tela/impressão) era preciso ficar
tirando print. Aqui o mesmo dado vira arquivo, organizado por TF e por moeda.

Regras que valem aqui:
  - NÃO recalcula nada. Lê o "css_state.json" que o indicador escreveu e
    desenha exatamente aqueles números (regra 5: app_state é só-leitura).
  - O período é HONESTO. Cada TF cobre um pedaço diferente (o JSON guarda as
    800 barras mais recentes), então cada imagem carrega a janela que ela
    realmente cobre, e o que faltou vai dito no meta.json e no rodapé da
    imagem — nunca um recorte silencioso.
  - Barra com t = 0 é descartada antes de desenhar. W1/MN saem com o começo
    zerado do exporter (1970) e, sem esse corte, metade da imagem vira uma
    linha reta no zero (é o mesmo cutLeadingEmpty() do live.js).

O desenho espelha o cssChart() do frontend: fundo escuro, cor por moeda igual
ao token --c-*, zero, caixa ±box com a zona pintada, exaustão ±0.5 e ±1.0,
separadores de dia/mês/ano.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import settings

# Ordem canônica (a mesma do core.js). Também é a ordem da legenda.
CCY_ORDER = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"]

# Espelha os tokens --c-* do frontend/styles.css (tema escuro). Se um dia a
# paleta mudar lá, muda aqui também — é o único lugar duplicado de propósito,
# porque PNG não sabe ler variável CSS.
PALETTE = {
    "USD": "#32e132",
    "EUR": "#38bdf8",
    "GBP": "#ff5555",
    "JPY": "#ff5cff",
    "CHF": "#cbd5e1",
    "CAD": "#fb923c",
    "AUD": "#facc15",
    "NZD": "#22d3ee",
}

# Do maior para o menor: uma pasta por TF, na ordem em que se lê um relatório.
TF_ORDER = ["MN", "W1", "D1", "H4", "H1", "M30", "M15", "M5"]

BG = "#0b0c0b"
FG = "#e5e7eb"
MUT = "#6b7280"
LINE = "#ffffff"
UP = "#22c55e"
DN = "#ef4444"
WARN = "#d97706"
BOX_FILL = "#d9ff52"

EXPORTS_DIR = Path(__file__).resolve().parent.parent / "exports"

# Fontes candidatas por SO. Sem TTF o Pillow cai na bitmap padrão (feia, mas
# não quebra) — num VPS Linux sem fontes instaladas é o que sobra.
MONO_FONTS = [
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/Consolas.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]
SANS_FONTS = [
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


class ExportError(Exception):
    """Erro que o endpoint devolve como 400 (entrada ruim ou sem dados)."""


# ---------- leitura ----------

def _mock_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "mock"


def load_css(data_dir: str | None = None) -> dict[str, Any]:
    """css_state.json cru (mock em modo MOCK)."""
    base = _mock_dir() if settings.mock else Path(data_dir or settings.mt5_files_dir)
    path = base / "css_state.json"
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except FileNotFoundError:
        raise ExportError(f"css_state.json não encontrado em {base}")
    except (OSError, json.JSONDecodeError) as exc:
        raise ExportError(f"css_state.json ilegível: {exc}")


def _tf_unit(tf: str) -> str:
    """Unidade do separador, igual ao cssChart(): MN=ano, D1/W1=mês, resto=dia."""
    return "y" if tf == "MN" else ("m" if tf in ("D1", "W1") else "d")


def _key(ts: float, unit: str) -> tuple:
    """Chave do separador. Usa o ts SEM shift (dia do servidor), como o dOp()
    do frontend — o rótulo é que vai em hora local. Manter as duas pontas
    iguais é o que faz o separador do PNG cair no mesmo lugar do app."""
    d = datetime.fromtimestamp(ts, tz=timezone.utc)
    if unit == "y":
        return (d.year,)
    if unit == "m":
        return (d.year, d.month)
    return (d.year, d.month, d.day)


def slice_tf(block: dict, t_from: float, t_to: float, ccys: list[str]) -> dict | None:
    """Recorta um TF no período pedido.

    Devolve {t, vals, covered, clipped} ou None quando o TF não tem nenhuma
    barra válida (histórico ainda baixando, TF que o broker não cobre).
    """
    hist = block.get("hist") or {}
    ts = hist.get("t") or []
    vals = hist.get("vals") or {}
    if not ts:
        return None

    valid = [i for i, t in enumerate(ts) if isinstance(t, (int, float)) and t > 0]
    if not valid:
        return None

    # A barra COBRE [t, t+dur) — não é um ponto. A duração é a distância até a
    # barra SEGUINTE (a última repete a de trás). Usar o mínimo global
    # subestimava: no MN o mínimo é o mês de 28 dias, então a barra de 01/10
    # "acabava" em 29/10 e sumia de uma janela que começasse no dia 30 — o MN
    # saía com uma barra só.
    ts_v = [float(ts[i]) for i in valid]
    durs = [ts_v[i + 1] - ts_v[i] for i in range(len(ts_v) - 1)]
    durs = [d if d > 0 else 0.0 for d in durs]
    dur = durs + [durs[-1] if durs else 0.0]
    if not any(dur):
        dur = [1.0] * len(ts_v)

    covered = (ts_v[0], ts_v[-1])
    cov_end = ts_v[-1] + dur[-1]        # fim do período coberto pela série
    step = _median([d for d in durs if d > 0]) or 1.0

    sel = [valid[k] for k in range(len(valid))
           if ts_v[k] + dur[k] > t_from and ts_v[k] <= t_to]
    if not sel:
        return None

    out_vals: dict[str, list] = {}
    for c in ccys:
        arr = vals.get(c) or []
        col = []
        for i in sel:
            v = arr[i] if i < len(arr) else None
            ok = isinstance(v, (int, float)) and not math.isnan(v)
            col.append(float(v) if ok else None)
        out_vals[c] = col

    return {
        "t": [float(ts[i]) for i in sel],
        "vals": out_vals,
        "covered": covered,
        "clipped": covered[0] > t_from + 1 or cov_end < t_to - 1,
        "step": step,
        "dropped_zero": len(ts) - len(valid),
    }


# ---------- desenho ----------

def _rgb(hx: str) -> tuple:
    return (int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16))


def _mix(base: str, color: str, a: float) -> tuple:
    """Mistura sobre o fundo (Pillow não compõe alfa no draw; fundo é sólido)."""
    b, c = _rgb(base), _rgb(color)
    return tuple(round(b[i] * (1 - a) + c[i] * a) for i in range(3))


_FONTS: dict = {}


def _font(px: int, mono: bool = False):
    from PIL import ImageFont
    key = (px, mono)
    if key in _FONTS:
        return _FONTS[key]
    for p in (MONO_FONTS if mono else SANS_FONTS):
        try:
            f = ImageFont.truetype(p, px)
            _FONTS[key] = f
            return f
        except Exception:
            continue
    try:
        f = ImageFont.load_default(size=px)
    except TypeError:            # Pillow < 10.1
        f = ImageFont.load_default()
    _FONTS[key] = f
    return f


def _hline(d, y: float, x0: float, x1: float, fill, width: int = 1,
           dash: int = 0, gap: int = 0) -> None:
    if not dash:
        d.line([(x0, y), (x1, y)], fill=fill, width=width)
        return
    x = x0
    while x < x1:
        d.line([(x, y), (min(x + dash, x1), y)], fill=fill, width=width)
        x += dash + gap


def _vline(d, x: float, y0: float, y1: float, fill, width: int = 1,
           dash: int = 0, gap: int = 0) -> None:
    if not dash:
        d.line([(x, y0), (x, y1)], fill=fill, width=width)
        return
    y = y0
    while y < y1:
        d.line([(x, y), (x, min(y + dash, y1))], fill=fill, width=width)
        y += dash + gap


def _median(nums: list[float]) -> float | None:
    """Mediana (o passo típico da série). Min() mente quando existe um buraco
    grande no histórico; a mediana não."""
    if not nums:
        return None
    s = sorted(nums)
    return float(s[len(s) // 2])


def _bars(n: int) -> str:
    return f"{n} barra" if n == 1 else f"{n} barras"


def _fmt_val(v: float) -> str:
    return f"{v:+.2f}" if abs(v) >= 0.005 else "0.00"


def _stats(col: list, box: float) -> dict:
    nums = [v for v in col if v is not None]
    if not nums:
        return {"last": None, "max": None, "min": None, "out": 0, "n": 0}
    return {
        "last": nums[-1],
        "max": max(nums),
        "min": min(nums),
        "out": sum(1 for v in nums if abs(v) > box),
        "n": len(nums),
    }


def _render(series: dict, ccys: list, *, tf: str, title: str,
            box: float, smax: float, shift: int, t_from: float, t_to: float,
            combined: bool, fmt_dt) -> Any:
    from PIL import Image, ImageDraw

    W, H = (1600, 900) if combined else (1600, 560)
    if len(series["t"]) == 1:
        # uma barra só não tem "gráfico": uma tela inteira para um punhado de
        # pontos espalhados parece defeito. Baixa a altura e vira um retrato.
        H = 460
    S = 2                     # supersampling: reduz depois (linha lisa)
    w, h = W * S, H * S
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)

    clipped = series["clipped"]
    # o aviso de recorte ganha linha própria: com 8 moedas a legenda ocupa a
    # linha inteira e os dois textos se sobrepunham
    T = (86 if clipped else 68) * S
    L, B = 70 * S, 46 * S
    # no "todas" sobra margem à direita para o NOME de cada linha terminar ali
    # (com 8 linhas cruzando, a legenda de cima não basta para seguir uma).
    R = (54 if combined else 26) * S
    x0, x1, y0, y1 = L, w - R, T, h - B
    t = series["t"]
    n = len(t)

    def X(j: int) -> float:
        if n < 2:                 # uma barra só: o ponto fica no centro
            return (x0 + x1) / 2
        return x0 + (x1 - x0) * (j / (n - 1))

    def Y(v: float) -> float:
        return y0 + (y1 - y0) * (1 - (v / smax + 1) / 2)

    f_title = _font(15 * S)
    f_sub = _font(10 * S, mono=True)
    f_tick = _font(9 * S, mono=True)
    f_leg = _font(10 * S, mono=True)

    # ---- cabeçalho ----
    d.text((x0, 16 * S), title, font=f_title, fill=FG)
    sub = f"{_bars(n)} · {fmt_dt(t[0])} → {fmt_dt(t[-1])}"
    d.text((x1 - d.textlength(sub, font=f_sub), 19 * S), sub, font=f_sub, fill=MUT)

    # ---- legenda (todas) ou estatística (uma moeda) ----
    yl = 44 * S
    if combined:
        cx = x0
        for c in ccys:
            st = _stats(series["vals"][c], box)
            if st["last"] is None:
                continue
            txt = f"{c} {_fmt_val(st['last'])}"
            tw = d.textlength(txt, font=f_leg)
            if cx + tw > x1:          # legenda não vaza para fora do gráfico
                break
            d.text((cx, yl), txt, font=f_leg, fill=PALETTE[c])
            cx += tw + 20 * S
    else:
        c = ccys[0]
        st = _stats(series["vals"][c], box)
        if st["last"] is not None:
            pct = (st["out"] / st["n"] * 100) if st["n"] else 0
            txt = (f"últ {_fmt_val(st['last'])} · máx {_fmt_val(st['max'])} · "
                   f"mín {_fmt_val(st['min'])} · {pct:.0f}% fora da caixa · "
                   f"escala ±{smax:.1f}")
            d.text((x0, yl), txt, font=f_leg, fill=MUT)

    # aviso de recorte, na linha de baixo (só quando o TF não cobre o pedido)
    if clipped:
        # só o lado que falta: dizer "a série cobre 2023 → 27/11" quando o
        # pedido é 13/10 → 28/11 esconde que o problema é o fim, não o começo
        cov = series["covered"]
        bits = []
        if cov[0] > t_from + 1:
            bits.append(f"começa em {fmt_dt(cov[0])}")
        if cov[1] < t_to - 1:
            bits.append(f"termina em {fmt_dt(cov[1])}")
        note = "recorte: pedido " + fmt_dt(t_from) + " → " + fmt_dt(t_to)
        if bits:
            note += " · a série " + " e ".join(bits)
        d.text((x1 - d.textlength(note, font=f_sub), 66 * S), note,
               font=f_sub, fill=WARN)

    # ---- zona da caixa ----
    d.rectangle([x0, Y(box), x1, Y(-box)], fill=_mix(BG, BOX_FILL, 0.08))

    # ---- níveis ----
    c_zero = _mix(BG, LINE, 0.18)
    c_soft = _mix(BG, LINE, 0.10)
    c_mid = _mix(BG, LINE, 0.16)
    c_box_up, c_box_dn = _mix(BG, UP, 0.45), _mix(BG, DN, 0.45)

    _hline(d, Y(0), x0, x1, c_zero, S, 5 * S, 4 * S)
    _hline(d, Y(box), x0, x1, c_box_up, S, 8 * S, 5 * S)
    _hline(d, Y(-box), x0, x1, c_box_dn, S, 8 * S, 5 * S)
    if smax >= 0.5:
        _hline(d, Y(0.5), x0, x1, c_soft, S, 2 * S, 4 * S)
        _hline(d, Y(-0.5), x0, x1, c_soft, S, 2 * S, 4 * S)
    if smax > 1.05:
        _hline(d, Y(1.0), x0, x1, c_mid, S, 5 * S, 4 * S)
        _hline(d, Y(-1.0), x0, x1, c_mid, S, 5 * S, 4 * S)

    # ---- eixo Y (passo folgado quando a escala abre muito) ----
    step_v = 0.5 if smax <= 1.5 else (1.0 if smax <= 4 else 2.0)
    half = int(math.floor(smax / step_v + 1e-9))
    for i in range(-half, half + 1):
        v = i * step_v
        if abs(v) > smax + 1e-9:
            continue
        yy = Y(v)
        txt = "0" if i == 0 else f"{v:+.1f}"
        d.text((x0 - 10 * S - d.textlength(txt, font=f_tick), yy - 5 * S),
               txt, font=f_tick, fill=MUT)

    # ---- separadores + rótulos ----
    unit = _tf_unit(tf)
    diffs = [t[i] - t[i - 1] for i in range(1, n) if t[i] > t[i - 1]]
    step = series.get("step") or (min(diffs) if diffs else 0)
    sep = []
    for i in range(1, n):
        # o gap só separa em intraday (fim de semana/feriado). Em D1 o próprio
        # gap do fim de semana é o passo normal e geraria um separador por dia.
        gap = unit == "d" and step and (t[i] - t[i - 1]) > step * 1.5
        if gap or _key(t[i], unit) != _key(t[i - 1], unit):
            sep.append(i)

    def seplabel(ts: float) -> str:
        # D1/W1/MN: o ts da barra é a meia-noite do SERVIDOR; deslocar aqui
        # jogaria a barra do dia 1º para o dia anterior (mês errado no rótulo).
        # É o mesmo critério do seplabel() do app (dOp p/ mês/ano, dSrv p/ dia).
        dt = datetime.fromtimestamp(ts if unit != "d" else ts - shift,
                                    tz=timezone.utc)
        if unit == "y":
            return str(dt.year)
        if unit == "m":
            return f"{dt.month:02d}/{str(dt.year)[-2:]}"
        return f"{dt.day:02d}/{dt.month:02d}"

    for i in sep:
        xs = (X(i) + X(i - 1)) / 2
        _vline(d, xs, y0, y1, _mix(BG, LINE, 0.12), S, 4 * S, 5 * S)

    # ---- rótulos do eixo X ----
    # Ordem: as PONTAS primeiro (o eixo nunca fica sem data) e depois os
    # separadores, que se anulam quando não couberem. Antes só o separador
    # desenhava, então uma janela de 21 dias num D1 saía com um único "11/26"
    # perdido na esquerda.
    # janela menor que ~1 dia: sem hora as duas pontas saem com a MESMA data
    short_day = unit == "d" and (t[-1] - t[0]) < 1.5 * 86400

    def xlabel(ts: float) -> str:
        if unit == "y":          # MN: a ponta precisa do mês, "2026 2026" não diz nada
            return _stamp(ts, 0, "%m/%y")
        if unit == "m":          # D1/W1: o ts é a meia-noite do servidor
            return _stamp(ts, 0, "%d/%m")
        if short_day:
            return _stamp(ts, shift, "%d/%m %H:%M")
        return _stamp(ts, shift, "%d/%m")

    placed: list = []

    def _room(left: float, tw: float) -> bool:
        return all(left + tw + 10 * S <= a or left >= b + 10 * S
                   for a, b in placed)

    ends = [(t[0], "l")] if n < 2 else [(t[0], "l"), (t[-1], "r")]
    end_txt = set()
    for ts, align in ends:
        txt = xlabel(ts)
        end_txt.add(txt)
        tw = d.textlength(txt, font=f_tick)
        left = x0 if align == "l" else x1 - tw
        d.text((left, y1 + 8 * S), txt, font=f_tick, fill=MUT)
        placed.append((left, left + tw))

    for i in sep:
        xs = (X(i) + X(i - 1)) / 2
        txt = seplabel(t[i])
        if txt in end_txt:      # "29/11" na ponta e "29/11" no separador: um só
            continue
        tw = d.textlength(txt, font=f_tick)
        left = xs - tw / 2
        if left < x0 - 2 * S or left + tw > x1 + 2 * S:
            continue
        if not _room(left, tw):
            continue
        d.text((left, y1 + 8 * S), txt, font=f_tick, fill=MUT)
        placed.append((left, left + tw))

    # ---- linhas ----
    lw = max(2, round(1.7 * S))
    for c in ccys:
        col = series["vals"][c]
        seg = []
        for j, v in enumerate(col):
            if v is None:
                if len(seg) > 1:
                    d.line(seg, fill=PALETTE[c], width=lw, joint="curve")
                seg = []
            else:
                seg.append((X(j), Y(v)))
        if len(seg) > 1:
            d.line(seg, fill=PALETTE[c], width=lw, joint="curve")

        last = next((j for j in range(n - 1, -1, -1) if col[j] is not None), None)
        if last is not None:
            cx, cy = X(last), Y(col[last])
            r = (6.0 if n == 1 else 3.4) * S
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      fill=PALETTE[c], outline=BG, width=S)

    # Nome no fim de cada linha (o "todas" com 8 cores é ilegível sem isso —
    # e com uma barra só não existe linha nenhuma, só o ponto: aí o rótulo é a
    # única forma de saber quem é quem). Valores próximos são empurrados.
    if combined:
        used: list = []
        for c in ccys:
            col = series["vals"][c]
            j = next((k for k in range(n - 1, -1, -1) if col[k] is not None), None)
            if j is None:
                continue
            ydot = Y(col[j])
            cy = ydot
            while any(abs(cy - u) < 12 * S for u in used):
                cy += 12 * S
            cy = min(cy, y1 - 8 * S)
            used.append(cy)
            if n > 1:
                # fio curto do ponto até o rótulo: com valores empilhados, o
                # nome precisa mostrar de QUAL linha ele é.
                d.line([(x1 + 2 * S, ydot), (x1 + 8 * S, cy)],
                       fill=PALETTE[c], width=S)
                lx = x1 + 9 * S
            else:
                lx = X(0) + 12 * S
            d.text((lx, cy - 5 * S), c, font=f_leg, fill=PALETTE[c])

    # uma barra só e uma moeda só: não há linha para olhar — o número grande
    # ao lado do ponto é a informação inteira.
    if not combined and n == 1:
        v = series["vals"][ccys[0]][0]
        if v is not None:
            d.text((X(0) + 16 * S, Y(v) - 15 * S), _fmt_val(v),
                   font=_font(26 * S), fill=PALETTE[ccys[0]])

    return img.resize((W, H), Image.LANCZOS)


# ---------- export ----------

def _stamp(ts: float, shift: int, fmt: str = "%d/%m %H:%M") -> str:
    return datetime.fromtimestamp(ts - shift, tz=timezone.utc).strftime(fmt)


def _gallery(folder_name: str, requested: tuple, shift: int,
             tfs: list, skipped: list, ccys: list) -> str:
    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    secs = []
    for tf in tfs:
        name = tf["tf"]
        cards = "".join(
            f'<a class="cell" href="{name}/{c}.png">'
            f'<img loading="lazy" src="{name}/{c}.png" alt="{c} {name}">'
            f'<span style="color:{PALETTE[c]}">{c}</span></a>'
            for c in ccys if c in tf["ccys"])
        note = ""
        if tf["clipped"]:
            note = (f'<p class="warn">pedido {_stamp(requested[0], shift, "%d/%m/%y %H:%M")} → '
                    f'{_stamp(requested[1], shift, "%d/%m/%y %H:%M")} · série disponível '
                    f'{_stamp(tf["from"], shift, "%d/%m/%y %H:%M")} → '
                    f'{_stamp(tf["to"], shift, "%d/%m/%y %H:%M")}</p>')
        secs.append(f"""
  <section>
    <h2>{name} <small>{_bars(tf["bars"])}</small></h2>
    {note}
    <a class="hero" href="{name}/todas.png"><img loading="lazy" src="{name}/todas.png" alt="todas as moedas {name}"></a>
    <div class="grid">{cards}</div>
  </section>""")

    skip_html = ""
    if skipped:
        items = "".join(f"<li><b>{s['tf']}</b> — {esc(s['why'])}</li>" for s in skipped)
        skip_html = f'<div class="skip"><h2>Não gerados</h2><ul>{items}</ul></div>'

    return f"""<!doctype html>
<html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CSS · {_stamp(requested[0], shift, "%d/%m/%y")} → {_stamp(requested[1], shift, "%d/%m/%y")}</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 24px; background: {BG}; color: {FG};
         font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }}
  header {{ max-width: 1400px; margin: 0 auto 28px; }}
  h1 {{ margin: 0 0 4px; font-size: 22px; }}
  h1 small, h2 small {{ color: {MUT}; font-weight: 400; font-size: 12px; }}
  h2 {{ margin: 0 0 10px; font-size: 16px; }}
  p {{ margin: 0 0 12px; color: {MUT}; }}
  .warn {{ color: {WARN}; font-size: 12px; }}
  section {{ max-width: 1400px; margin: 0 auto 40px; }}
  .hero img {{ width: 100%; border: 1px solid #ffffff22; border-radius: 10px; display: block; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
           gap: 12px; margin-top: 12px; }}
  .cell {{ position: relative; display: block; }}
  .cell img {{ width: 100%; border: 1px solid #ffffff14; border-radius: 8px; display: block; }}
  .cell span {{ position: absolute; left: 8px; top: 6px; font: 600 12px ui-monospace, monospace; }}
  .skip {{ max-width: 1400px; margin: 0 auto; padding: 16px; border: 1px solid #ffffff14;
           border-radius: 10px; }}
  .skip ul {{ margin: 0; padding-left: 18px; color: {MUT}; }}
  footer {{ max-width: 1400px; margin: 0 auto; color: {MUT}; font-size: 12px; }}
</style>
<body>
<header>
  <h1>Força das moedas · {_stamp(requested[0], shift, "%d/%m/%y %H:%M")} → {_stamp(requested[1], shift, "%d/%m/%y %H:%M")}</h1>
  <p>{len(ccys)} moeda(s) · {len(tfs)} timeframe(s) · gerado em {datetime.now().strftime("%d/%m/%Y %H:%M")} ·
     pasta <code>{esc(folder_name)}</code></p>
</header>
{"".join(secs)}
{skip_html}
<footer>Os números vêm do css_state.json exportado pelo indicador no MT5 — nada aqui é recalculado.
O eixo do tempo está no mesmo fuso que o app mostra.</footer>
</body></html>
"""


def export_css(data_dir, t_from: float, t_to: float, *,
               ccys: list | None = None, tfs: list | None = None,
               shift: int = 0, account: str = "") -> dict:
    """Gera a pasta de PNGs e devolve o manifesto."""
    if t_to <= t_from:
        raise ExportError("o fim do período precisa ser depois do início")

    state = load_css(data_dir)
    ccys = [c for c in CCY_ORDER if c in (ccys or CCY_ORDER)]
    if not ccys:
        raise ExportError("nenhuma moeda válida selecionada")

    blocks = {b.get("tf"): b for b in (state.get("tfs") or []) if b.get("tf")}
    order = [tf for tf in TF_ORDER if tf in blocks] + \
            [tf for tf in blocks if tf not in TF_ORDER]
    want = [tf for tf in order if not tfs or tf in set(tfs)]
    if not want:
        raise ExportError("nenhum timeframe válido selecionado")

    box = float(state.get("box") or 0.2)
    smax_state = float(state.get("scale_max") or 1.0)

    def _fmt_for(tf: str):
        """Rótulo de data do TF: intraday em hora local (como o app), diário
        para cima só a data — '13/10 18:00' numa barra D1 é confuso e o dia
        nem é o do candle."""
        if _tf_unit(tf) == "d":
            return lambda ts: _stamp(ts, shift)
        return lambda ts: _stamp(ts, 0, "%d/%m/%y")

    def _smax(ser: dict) -> float:
        """Escala vertical do TF — a mesma conta do cssYZoom="auto" do app:
        parte do scale_max do indicador e abre só se um pico passar dele.
        É POR TF de propósito: um spike no M5 não achata o H1."""
        peak = smax_state
        for c in ccys:
            peak = max([peak] + [abs(v) for v in ser["vals"][c] if v is not None])
        return math.ceil(peak * 1.08 * 100) / 100 if peak > smax_state else smax_state

    stamp = time.strftime("%H%M%S")
    folder_name = (f"css_{_stamp(t_from, shift, '%Y-%m-%d')}"
                   f"_{_stamp(t_to, shift, '%Y-%m-%d')}_{stamp}")
    folder = EXPORTS_DIR / folder_name
    k = 2
    while folder.exists():
        folder = EXPORTS_DIR / f"{folder_name}-{k}"
        k += 1
    folder.mkdir(parents=True)

    tfs_out: list = []
    skipped: list = []
    files: list = []

    for tf in want:
        ser = slice_tf(blocks[tf], t_from, t_to, ccys)
        if not ser:
            skipped.append({"tf": tf, "why": "nenhuma barra cobre esse período"})
            continue

        (folder / tf).mkdir()
        smax = _smax(ser)
        fmt_dt = _fmt_for(tf)
        img = _render(ser, ccys, tf=tf, title=f"Todas as moedas · {tf}", box=box,
                      smax=smax, shift=shift, t_from=t_from, t_to=t_to,
                      combined=True, fmt_dt=fmt_dt)
        img.save(folder / tf / "todas.png", optimize=True)
        files.append(f"{tf}/todas.png")

        for c in ccys:
            if all(v is None for v in ser["vals"][c]):
                continue
            one = {**ser, "vals": {c: ser["vals"][c]}}
            img = _render(one, [c], tf=tf, title=f"{c} · força · {tf}", box=box,
                          smax=smax, shift=shift, t_from=t_from, t_to=t_to,
                          combined=False, fmt_dt=fmt_dt)
            img.save(folder / tf / f"{c}.png", optimize=True)
            files.append(f"{tf}/{c}.png")

        tfs_out.append({
            "tf": tf,
            "bars": len(ser["t"]),
            "from": int(ser["t"][0]),
            "to": int(ser["t"][-1]),
            "clipped": ser["clipped"],
            "scale": smax,
            "ccys": [c for c in ccys if any(v is not None for v in ser["vals"][c])],
        })

    if not tfs_out:
        raise ExportError("nenhum timeframe tem barras nesse período — escolha uma janela mais recente")

    meta = {
        "generated_at": int(time.time()),
        "generated_at_iso": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "account": account,
        "source": "css_state.json",
        "state_ts": state.get("ts"),
        "state_ts_iso": _stamp(float(state["ts"]), shift, "%Y-%m-%d %H:%M") if state.get("ts") else None,
        "requested": {
            "from": int(t_from),
            "to": int(t_to),
            "from_iso": _stamp(t_from, shift, "%Y-%m-%d %H:%M"),
            "to_iso": _stamp(t_to, shift, "%Y-%m-%d %H:%M"),
        },
        "shift_s": shift,
        "box": box,
        "scale_max": smax_state,
        "ccys": ccys,
        "tfs": tfs_out,
        "skipped": skipped,
        "files": files,
    }
    (folder / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "index.html").write_text(
        _gallery(folder.name, (t_from, t_to), shift, tfs_out, skipped, ccys),
        encoding="utf-8")

    return {
        "folder": folder.name,
        "path": str(folder),
        "url": f"/exports/{folder.name}/index.html",
        "files": len(files),
        "ccys": ccys,
        "tfs": tfs_out,
        "skipped": skipped,
    }
