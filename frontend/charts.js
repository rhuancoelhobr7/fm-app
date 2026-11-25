/* charts.js — primitivas de gráfico compartilhadas (SVG puro, sem lib).
   Estilo Haulix: gráficos em área Índigo/semântica, barras em cápsula sobre
   trilho escuro com degradê Ciano, anéis de progresso, velocímetro radial e
   tanque de nível líquido. */
"use strict";

const chScale = (v, lo, hi) => (hi - lo < 1e-12 ? 0.5 : (v - lo) / (hi - lo));

let chGradN = 0;
const chGradId = (pfx) => `${pfx}-${++chGradN}`;

const chAreaGrad = (id, col, top = 0.36) =>
  `<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
     <stop offset="0%" stop-color="${col}" stop-opacity="${top}"/>
     <stop offset="75%" stop-color="${col}" stop-opacity=".06"/>
     <stop offset="100%" stop-color="${col}" stop-opacity="0"/>
   </linearGradient>`;

const chBarGrad = (id, col, dir = "up") =>
  `<linearGradient id="${id}" x1="0" y1="${dir === "up" ? 0 : 1}" x2="0" y2="${dir === "up" ? 1 : 0}">
     <stop offset="0%" stop-color="${col}" stop-opacity="1"/>
     <stop offset="100%" stop-color="${col}" stop-opacity=".32"/>
   </linearGradient>`;

/* ---------- linha / área (curva de saldo estilo On-Time Delivery) ---------- */
function lineChart(pts, opts = {}) {
  if (!pts || pts.length < 2) return "";
  const W = 600, H = opts.H || 150, P = 8, PB = 16;
  const vs = pts.map((p) => p[1]);
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
  let lo = Math.min(...vs), hi = Math.max(...vs);
  if (hi - lo < 1e-9) { hi += 1; lo -= 1; }
  const pad = (hi - lo) * 0.08;
  lo -= pad; hi += pad;

  const x = (t) => (P + (W - 2 * P) * chScale(t, t0, t1)).toFixed(1);
  const y = (v) => (P + (H - P - PB) * (1 - chScale(v, lo, hi))).toFixed(1);
  const line = pts.map((p) => `${x(p[0])},${y(p[1])}`).join(" ");
  const first = vs[0], lastV = vs[vs.length - 1];
  const col = opts.color || (lastV >= first ? "var(--indigo)" : "var(--dn)");

  /* grid horizontal discreto */
  const grid = [0.25, 0.5, 0.75].map((f) => {
    const gy = (P + (H - P - PB) * f).toFixed(1);
    return `<line x1="${P}" y1="${gy}" x2="${W - P}" y2="${gy}" stroke="var(--line)" stroke-dasharray="2 4"/>`;
  }).join("");

  const base = `<line x1="${x(t0)}" y1="${y(first)}" x2="${x(t1)}" y2="${y(first)}"
      stroke="var(--line-2)" stroke-width="1" stroke-dasharray="3 3"/>`;

  const g = chGradId("ln");
  return `<svg class="ch-line" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <defs>${chAreaGrad(g, col, 0.42)}</defs>
      ${grid}
      <polygon points="${x(t0)},${H - PB} ${line} ${x(t1)},${H - PB}" fill="url(#${g})"/>
      ${base}
      <polyline points="${line}" fill="none" stroke="${col}" stroke-width="2"
        vector-effect="non-scaling-stroke" stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="${x(t1)}" cy="${y(lastV)}" r="6" fill="${col}" opacity=".25"/>
      <circle cx="${x(t1)}" cy="${y(lastV)}" r="3" fill="${col}"/>
    </svg>`;
}

/* ---------- barras em cápsula com trilho escuro (estilo Fleet Utilization) ---------- */
function barChart(rows, opts = {}) {
  if (!rows || !rows.length) return "";
  const n = rows.length, H = opts.H || 135, GAP = 8, PB = 16, BWmin = opts.bw || 26;
  const W = Math.max(opts.w || 0, n * (BWmin + GAP) + GAP, 240);
  const fatia = Math.min(W / n, 150);
  const BW = Math.max(BWmin, Math.min(54, fatia - GAP));
  const x0 = (W - n * fatia) / 2;

  const vals = rows.map((r) => r.value);
  const alto = Math.max(0, ...vals);
  const baixo = Math.abs(Math.min(0, ...vals));
  const util = (H - PB) * 0.92;
  const span = alto + baixo || 1;
  const zeroY = alto ? util * (alto / span) : 0;

  const gUp = chGradId("bu"), gDn = chGradId("bd");
  const upCol = opts.upColor || "var(--cyan)";
  const dnCol = opts.dnColor || "var(--dn)";

  const barras = rows.map((r, i) => {
    const bx = x0 + i * fatia + (fatia - BW) / 2;
    const escala = r.value >= 0 ? zeroY / (alto || 1) : (util - zeroY) / (baixo || 1);
    const h = Math.max(3, Math.abs(r.value) * escala);
    const by = r.value >= 0 ? zeroY - h : zeroY;
    const fill = r.value > 0 ? `url(#${gUp})` : r.value < 0 ? `url(#${gDn})` : "var(--mut)";
    /* trilho em cápsula escura atrás da barra */
    const track = `<rect x="${bx.toFixed(1)}" y="4" width="${BW.toFixed(1)}" height="${(util - 4).toFixed(1)}" rx="6" fill="var(--ctrl)" opacity=".7"/>`;
    return `${track}
      <rect x="${bx.toFixed(1)}" y="${by.toFixed(1)}" width="${BW.toFixed(1)}" height="${h.toFixed(1)}"
        rx="6" fill="${fill}"><title>${r.hint || r.label}</title></rect>
      <text class="ch-lab" x="${(bx + BW / 2).toFixed(1)}" y="${H - 3}" text-anchor="middle">${r.label}</text>`;
  }).join("");

  return `<svg class="ch-bars" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">
      <defs>${chBarGrad(gUp, upCol, "up")}${chBarGrad(gDn, dnCol, "dn")}</defs>
      <line x1="0" y1="${zeroY}" x2="${W}" y2="${zeroY}" stroke="var(--line-2)" stroke-width="1"/>
      ${barras}
    </svg>`;
}

/* ---------- barra horizontal comparativa ---------- */
function hbars(rows) {
  if (!rows || !rows.length) return `<div class="empty">Sem dados no período.</div>`;
  const mx = Math.max(1e-9, ...rows.map((r) => Math.abs(r.value)));
  return `<div class="hbars">` + rows.map((r) => {
    const pct = (Math.abs(r.value) / mx) * 100;
    const cl = r.value > 0 ? "up" : r.value < 0 ? "dn" : "";
    return `<div class="hbar">
        <span class="hb-lab" title="${r.label}">${r.label}</span>
        <span class="hb-track"><i class="${cl}" style="width:${pct.toFixed(1)}%"></i></span>
        <span class="hb-val ${cl}">${r.text}</span>
      </div>`;
  }).join("") + `</div>`;
}

/* ---------- heatmap dia-da-semana × hora ---------- */
const DOW = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];
function heatmap(cells) {
  if (!cells || !cells.length) return `<div class="empty">Sem dados no período.</div>`;
  const mapa = new Map(cells.map((c) => [`${c.dow}:${c.hour}`, c]));
  const mx = Math.max(1e-9, ...cells.map((c) => Math.abs(c.net)));
  const horas = [...new Set(cells.map((c) => c.hour))].sort((a, b) => a - b);
  const dows = [...new Set(cells.map((c) => c.dow))].sort((a, b) => a - b);

  const head = `<tr><th></th>${horas.map((h) => `<th>${String(h).padStart(2, "0")}</th>`).join("")}</tr>`;
  const linhas = dows.map((d) => `<tr><th>${DOW[d]}</th>` + horas.map((h) => {
    const c = mapa.get(`${d}:${h}`);
    if (!c) return `<td class="hm-off"></td>`;
    const a = (0.18 + 0.82 * (Math.abs(c.net) / mx)).toFixed(2);
    const cor = c.net > 0 ? "var(--up)" : c.net < 0 ? "var(--dn)" : "var(--mut)";
    return `<td style="background:${cor};opacity:${a}"
        title="${DOW[d]} ${h}h · ${c.n} trade(s) · ${signed(c.net)}"></td>`;
  }).join("") + `</tr>`).join("");

  return `<div class="hm-wrap"><table class="hm">${head}${linhas}</table></div>`;
}

/* ---------- anéis de meta ---------- */
const RING_W = 100, RING_R = 40, RING_SW = 9;
const ringXY = (a) => [50 + RING_R * Math.cos(a), 50 + RING_R * Math.sin(a)];
function ringPath(a0, a1) {
  const [x0, y0] = ringXY(a0), [x1, y1] = ringXY(a1);
  const grande = a1 - a0 > Math.PI ? 1 : 0;
  return `M ${x0.toFixed(2)} ${y0.toFixed(2)} A ${RING_R} ${RING_R} 0 ${grande} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
}
const TAU = Math.PI * 2, TOPO = -Math.PI / 2;

function ringSvg(inner, centro, sub) {
  return `<div class="ring">
    <svg viewBox="0 0 ${RING_W} ${RING_W}" role="img" aria-hidden="true">${inner}</svg>
    <div class="ring-mid">
      <b>${centro}</b>
      ${sub ? `<span>${sub}</span>` : ""}
    </div>
  </div>`;
}

function ringSegments(feitos, total, tone = "up") {
  const n = Math.max(1, Math.min(24, total | 0));
  const gap = n > 1 ? Math.min(0.22, 1.2 / n) : 0;
  const passo = TAU / n;
  const fatias = [];
  for (let i = 0; i < n; i++) {
    const a0 = TOPO + i * passo + gap / 2;
    const a1 = TOPO + (i + 1) * passo - gap / 2;
    const on = i < feitos;
    fatias.push(`<path d="${ringPath(a0, a1)}" fill="none" stroke-linecap="round"
      stroke-width="${RING_SW}" class="${on ? "ring-on " + tone : "ring-off"}"/>`);
  }
  return ringSvg(fatias.join(""), `${feitos}<i>/${n}</i>`);
}

function ringArc(frac, tone = "accent", centro = "", sub = "") {
  const f = Math.max(0, Math.min(1, frac || 0));
  const trilho = `<circle cx="50" cy="50" r="${RING_R}" fill="none" stroke-width="${RING_SW}" class="ring-off"/>`;
  const cheio = f >= 0.999;
  const arco = f <= 0.001 ? "" : cheio
    ? `<circle cx="50" cy="50" r="${RING_R}" fill="none" stroke-width="${RING_SW}" class="ring-on ${tone}"/>`
    : `<path d="${ringPath(TOPO, TOPO + TAU * f)}" fill="none" stroke-linecap="round" stroke-width="${RING_SW}" class="ring-on ${tone}"/>`;
  return ringSvg(trilho + arco, centro, sub);
}

/* ---------- gauge radial velocímetro (Imagem 1) ---------- */
function radialGauge(frac, valueText, subText = "") {
  const f = Math.max(0, Math.min(1, frac || 0));
  const cx = 70, cy = 62, r = 46;
  const aStart = Math.PI * 0.78, aEnd = Math.PI * 2.22;
  const span = aEnd - aStart;
  const pt = (a, rad = r) => [cx + rad * Math.cos(a), cy + rad * Math.sin(a)];
  const arc = (a0, a1) => {
    const [x0, y0] = pt(a0), [x1, y1] = pt(a1);
    const large = a1 - a0 > Math.PI ? 1 : 0;
    return `M ${x0.toFixed(1)} ${y0.toFixed(1)} A ${r} ${r} 0 ${large} 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  };
  const aVal = aStart + span * f;
  const [nx, ny] = pt(aVal, r - 12);
  const gId = chGradId("rg");
  return `<svg class="g-svg" viewBox="0 0 140 108" aria-hidden="true">
    <defs>
      <linearGradient id="${gId}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="var(--up)"/>
        <stop offset="55%" stop-color="var(--warn)"/>
        <stop offset="100%" stop-color="var(--dn)"/>
      </linearGradient>
    </defs>
    <path d="${arc(aStart, aEnd)}" fill="none" stroke="var(--ctrl-2)" stroke-width="8" stroke-linecap="round"/>
    <path d="${arc(aStart, aVal)}" fill="none" stroke="url(#${gId})" stroke-width="8" stroke-linecap="round"/>
    <line x1="${cx}" y1="${cy}" x2="${nx.toFixed(1)}" y2="${ny.toFixed(1)}" stroke="var(--text)" stroke-width="2.2" stroke-linecap="round"/>
    <circle cx="${cx}" cy="${cy}" r="3.5" fill="var(--text)"/>
    <text x="${cx}" y="92" text-anchor="middle" fill="var(--text)" font-family="var(--mono)" font-size="14" font-weight="700">${valueText}</text>
    ${subText ? `<text x="${cx}" y="104" text-anchor="middle" fill="var(--mut)" font-family="var(--mono)" font-size="9">${subText}</text>` : ""}
  </svg>`;
}

/* ---------- gauge tanque líquido (Imagem 1) ---------- */
function tankGauge(frac, valueText, chipText = "", color = "var(--warn)") {
  const f = Math.max(0.06, Math.min(0.95, frac || 0));
  const clipId = chGradId("tk");
  const yTop = 100 - f * 84;
  return `<svg class="g-svg" viewBox="0 0 120 108" aria-hidden="true">
    <defs>
      <clipPath id="${clipId}"><circle cx="60" cy="54" r="42"/></clipPath>
    </defs>
    <circle cx="60" cy="54" r="43" fill="var(--ctrl)" stroke="var(--line-2)" stroke-width="1.5"/>
    <g clip-path="url(#${clipId})">
      <path d="M 10 ${yTop.toFixed(1)} Q 35 ${(yTop - 5).toFixed(1)} 60 ${yTop.toFixed(1)} T 110 ${yTop.toFixed(1)} L 110 105 L 10 105 Z"
        fill="${color}" opacity=".85"/>
    </g>
    <text x="60" y="50" text-anchor="middle" fill="var(--text)" font-family="var(--mono)" font-size="13" font-weight="700">${valueText}</text>
    ${chipText ? `<text x="60" y="66" text-anchor="middle" fill="var(--dim)" font-family="var(--mono)" font-size="9.5">${chipText}</text>` : ""}
  </svg>`;
}
