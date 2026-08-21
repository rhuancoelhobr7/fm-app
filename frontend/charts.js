/* charts.js — primitivas de gráfico compartilhadas (SVG puro, sem lib).

   Carregado depois do core.js e antes das páginas. Todo desenho aqui é
   viewBox + preserveAspectRatio, então o SVG estica sozinho na largura do
   card e não precisa saber de pixel nenhum.

   Regra de cor: nada de hex aqui. Cor sai de token do styles.css
   (`var(--up)`, `var(--dn)`…), que é o que faz o gráfico repintar sozinho na
   troca de tema — sem re-render. */
"use strict";

/* normaliza um valor pra 0..1 dentro da faixa (lo, hi). */
const chScale = (v, lo, hi) => (hi - lo < 1e-12 ? 0.5 : (v - lo) / (hi - lo));

/* ---------- degradês (fase UI) ----------
   Área de curva e barra deixam de ser cor chapada com opacidade e passam a
   degradê. `<defs>` exige id ÚNICO no documento: dois gráficos na mesma tela
   com o mesmo id fazem o segundo herdar o preenchimento do primeiro — daí o
   contador. Nada de hex aqui: a parada é `stop-color` num token, então a
   troca de tema repinta sem re-render, como o resto do arquivo. */
let chGradN = 0;
const chGradId = (pfx) => `${pfx}-${++chGradN}`;

/* degradê VERTICAL pra área sob a linha: forte encostado na curva, some no eixo */
const chAreaGrad = (id, col, top = 0.34) =>
  `<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
     <stop offset="0%" stop-color="${col}" stop-opacity="${top}"/>
     <stop offset="70%" stop-color="${col}" stop-opacity=".06"/>
     <stop offset="100%" stop-color="${col}" stop-opacity="0"/>
   </linearGradient>`;

/* degradê da barra: o topo (onde o olho pousa) é a cor cheia */
const chBarGrad = (id, col, dir = "up") =>
  `<linearGradient id="${id}" x1="0" y1="${dir === "up" ? 0 : 1}" x2="0" y2="${dir === "up" ? 1 : 0}">
     <stop offset="0%" stop-color="${col}" stop-opacity="1"/>
     <stop offset="100%" stop-color="${col}" stop-opacity=".42"/>
   </linearGradient>`;

/* ---------- linha (curva de saldo) ----------
   opts: {H}. Desenha a área, a linha, o ponto final e um tracejado no valor
   INICIAL — que é o que responde "o período está no azul?" de um olhar. */
function lineChart(pts, opts = {}) {
  if (!pts || pts.length < 2) return "";
  const W = 600, H = opts.H || 150, P = 8, PB = 16;
  const vs = pts.map((p) => p[1]);
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
  let lo = Math.min(...vs), hi = Math.max(...vs);
  if (hi - lo < 1e-9) { hi += 1; lo -= 1; }
  /* 6% de folga em cima e embaixo: sem isso o pico encosta na borda e o
     ponto final fica cortado pela metade */
  const pad = (hi - lo) * 0.06;
  lo -= pad; hi += pad;

  const x = (t) => (P + (W - 2 * P) * chScale(t, t0, t1)).toFixed(1);
  const y = (v) => (P + (H - P - PB) * (1 - chScale(v, lo, hi))).toFixed(1);
  const line = pts.map((p) => `${x(p[0])},${y(p[1])}`).join(" ");
  const first = vs[0], lastV = vs[vs.length - 1];
  const col = lastV >= first ? "var(--up)" : "var(--dn)";

  /* linha do ponto de partida: dá para ver na hora se o período está no azul */
  const base = `<line x1="${x(t0)}" y1="${y(first)}" x2="${x(t1)}" y2="${y(first)}"
      stroke="var(--line-2)" stroke-width="1" stroke-dasharray="3 3"/>`;

  const g = chGradId("ln");
  return `<svg class="ch-line" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <defs>${chAreaGrad(g, col)}</defs>
      <polygon points="${x(t0)},${H - PB} ${line} ${x(t1)},${H - PB}" fill="url(#${g})"/>
      ${base}
      <polyline points="${line}" fill="none" stroke="${col}" stroke-width="1.8"
        vector-effect="non-scaling-stroke" stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="${x(t1)}" cy="${y(lastV)}" r="6" fill="${col}" opacity=".2"/>
      <circle cx="${x(t1)}" cy="${y(lastV)}" r="3" fill="${col}"/>
    </svg>`;
}

/* ---------- barras com sinal (P&L por dia) ----------
   rows: [{label, value, hint}]. Zero fica numa linha só, e a barra cresce
   pra cima ou pra baixo dela — que é como se lê resultado. */
function barChart(rows, opts = {}) {
  if (!rows || !rows.length) return "";
  const n = rows.length, H = opts.H || 130, GAP = 6, PB = 15, BWmin = opts.bw || 26;

  /* `opts.w` = largura útil do card. Sem ela, um período de 4 dias desenhava
     4 barrinhas de 26px encostadas à esquerda e deixava o resto do bloco em
     branco. Com ela o gráfico ocupa a largura toda: cada item ganha uma FATIA
     igual e a barra é centrada dentro dela — engorda até 72px e, passando
     disso, o que cresce é o respiro entre elas. Muitos dias: o W volta a ser
     ditado pelo conteúdo e o .rp-scroll rola, como antes. */
  const W = Math.max(opts.w || 0, n * (BWmin + GAP) + GAP, 240);
  /* teto na fatia: sem ele, 4 dias num card de 1500px viravam 4 barras
     separadas por 300px de nada — "preencher" não é espalhar. Com o teto o
     grupo tem densidade de gráfico e fica CENTRADO na largura que sobrou. */
  const fatia = Math.min(W / n, 160);
  const BW = Math.max(BWmin, Math.min(72, fatia - GAP));
  const x0 = (W - n * fatia) / 2;

  const vals = rows.map((r) => r.value);
  /* O zero fica onde os dados pedem: a faixa útil é dividida entre o maior
     ganho e a maior perda na proporção deles. Um split fixo (metade pra cada
     lado) joga fora metade da altura quando um dos lados é pequeno — que é o
     caso comum, já que dia ruim costuma ser menor que dia bom. */
  const alto = Math.max(0, ...vals);
  const baixo = Math.abs(Math.min(0, ...vals));
  const util = (H - PB) * 0.94;
  const span = alto + baixo || 1;
  const zeroY = alto ? util * (alto / span) : 0;

  const gUp = chGradId("bu"), gDn = chGradId("bd");
  const barras = rows.map((r, i) => {
    const bx = x0 + i * fatia + (fatia - BW) / 2;
    const escala = r.value >= 0 ? zeroY / (alto || 1) : (util - zeroY) / (baixo || 1);
    const h = Math.max(1, Math.abs(r.value) * escala);
    const by = r.value >= 0 ? zeroY - h : zeroY;
    const fill = r.value > 0 ? `url(#${gUp})` : r.value < 0 ? `url(#${gDn})` : "var(--mut)";
    return `<rect x="${bx.toFixed(1)}" y="${by.toFixed(1)}" width="${BW.toFixed(1)}" height="${h.toFixed(1)}"
        rx="3" fill="${fill}"><title>${r.hint || r.label}</title></rect>
      <text class="ch-lab" x="${(bx + BW / 2).toFixed(1)}" y="${H - 4}" text-anchor="middle">${r.label}</text>`;
  }).join("");

  return `<svg class="ch-bars" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">
      <defs>${chBarGrad(gUp, "var(--up)", "up")}${chBarGrad(gDn, "var(--dn)", "dn")}</defs>
      <line x1="0" y1="${zeroY}" x2="${W}" y2="${zeroY}" stroke="var(--line-2)" stroke-width="1"/>
      ${barras}
    </svg>`;
}

/* ---------- barra horizontal comparativa (por par, por cesta) ----------
   Uma linha por item, largura proporcional ao maior |valor| da lista. */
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

/* ---------- heatmap dia-da-semana × hora ----------
   cells: [{dow, hour, net, n}]. Intensidade pelo |net| relativo ao maior;
   verde/vermelho pelo sinal. Célula sem trade fica vazia, não neutra — vazio
   e "zerou" são coisas diferentes. */
const DOW = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];

function heatmap(cells) {
  if (!cells || !cells.length) return `<div class="empty">Sem dados no período.</div>`;
  const mapa = new Map(cells.map((c) => [`${c.dow}:${c.hour}`, c]));
  const mx = Math.max(1e-9, ...cells.map((c) => Math.abs(c.net)));
  /* só as horas que têm algo: 24 colunas num iPhone viram tiras ilegíveis */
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

/* ---------- anéis de meta (fase D+) ----------
   Duas formas, uma família visual só. A escolha não é estética: contagem e
   proporção se leem diferente.

   `ringSegments` — unidades CONTÁVEIS (dias válidos). Cinco fatias separadas,
   as cumpridas preenchidas. Um arco liso diria "40%" onde a pergunta é
   "faltam 3". E, de propósito, as fatias são SLOTS, não uma linha do tempo:
   dia válido não precisa ser consecutivo, e um arco contínuo sugeriria
   sequência.

   `ringArc` — proporção contínua (lucro, drawdown, prazo).

   Cor sai de token, e nunca sozinha: quem chama sempre põe o número e o
   rótulo do lado, senão a informação seria só a cor. */

const RING_W = 100, RING_R = 40, RING_SW = 9;
const ringXY = (a) => [50 + RING_R * Math.cos(a), 50 + RING_R * Math.sin(a)];

/* arco de `a0` a `a1` (radianos, 0 = 3h). Começa no topo e anda no sentido
   horário — é como se lê um relógio, e o olho já sabe onde é "cheio". */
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
  const gap = n > 1 ? Math.min(0.22, 1.2 / n) : 0;   /* respiro entre fatias */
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
  /* trilho inteiro sempre visível: sem ele, 10% e 90% têm a mesma silhueta */
  const trilho = `<circle cx="50" cy="50" r="${RING_R}" fill="none"
    stroke-width="${RING_SW}" class="ring-off"/>`;
  /* 100% não fecha com <path> (o arco degenera): vira círculo */
  const cheio = f >= 0.999;
  const arco = f <= 0.001 ? "" : cheio
    ? `<circle cx="50" cy="50" r="${RING_R}" fill="none" stroke-width="${RING_SW}"
        class="ring-on ${tone}"/>`
    : `<path d="${ringPath(TOPO, TOPO + TAU * f)}" fill="none" stroke-linecap="round"
        stroke-width="${RING_SW}" class="ring-on ${tone}"/>`;
  return ringSvg(trilho + arco, centro, sub);
}
