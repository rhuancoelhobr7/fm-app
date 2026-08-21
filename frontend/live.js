/* FM App — páginas ao vivo: Trade e Análise.
   Todo o desenho dos painéis (conta, dia, execução, CSS, IFM, ATR) e a
   execução de cesta da fase 3. Carrega DEPOIS do core.js, de quem usa os
   helpers ($, fmt, dSrv, api, render…) e onde registra as duas páginas
   no fim do arquivo.

   Por que dois PAGES e não um: no celular a página única tinha ~4.000px de
   rolagem, e o render() refazia o gráfico de 500 barras a cada tick do WS
   mesmo com o painel de conta na tela. */
"use strict";

/* TF ativo de cada painel (persistido) */
let cssTf = localStorage.getItem("css_tf") || "H4";
let ifmTf = localStorage.getItem("ifm_tf") || "H4";
let metTf = localStorage.getItem("met_tf") || "M30";

function renderAccount(acc) {
  if (!acc || !acc.connected || !acc.account) {
    $("acc-server").textContent = "offline";
    ["acc-equity", "acc-balance", "acc-profit", "acc-free"].forEach((id) => ($(id).textContent = "—"));
    $("positions").innerHTML = `<div class="empty">MT5 desconectado.</div>`;
    return;
  }
  const a = acc.account;
  $("acc-server").textContent = `${a.login} · ${a.server}`;
  $("acc-equity").textContent = fmt(a.equity);
  $("acc-balance").textContent = fmt(a.balance);
  const p = $("acc-profit");
  p.textContent = signed(a.profit);
  p.className = clsPnl(a.profit);
  $("acc-free").textContent = fmt(a.margin_free);

  const box = $("positions");
  if (!acc.positions.length) {
    box.innerHTML = `<div class="empty">Nenhuma posição aberta.</div>`;
    return;
  }
  box.innerHTML = acc.positions.map((pos) => `
    <div class="pos">
      <span><span class="sym">${pos.symbol}</span> <span class="side-${pos.type}">${pos.type === "buy" ? "▲ BUY" : "▼ SELL"}</span> ${fmt(pos.volume, 2)}</span>
      <span>${fmt(pos.price_open, 5)} → ${fmt(pos.price_current, 5)}</span>
      <span class="${clsPnl(pos.profit)}">${signed(pos.profit)}</span>
      <span class="sub">SL ${pos.sl ? fmt(pos.sl, 5) : "—"} · TP ${pos.tp ? fmt(pos.tp, 5) : "—"}</span>
    </div>`).join("");
}

/* ---------- render: dia (fase 2) ---------- */
function eqSvg(pts) {
  if (!pts || pts.length < 2) return `<div class="empty">Coletando equity…</div>`;
  const W = 600, H = 110, P = 6;
  const vs = pts.map((p) => p[1]);
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
  let lo = Math.min(...vs), hi = Math.max(...vs);
  if (hi - lo < 1e-9) { hi += 1; lo -= 1; }
  const x = (t) => (P + (W - 2 * P) * (t - t0) / (t1 - t0)).toFixed(1);
  const y = (v) => (P + (H - 2 * P) * (1 - (v - lo) / (hi - lo))).toFixed(1);
  const line = pts.map((p) => `${x(p[0])},${y(p[1])}`).join(" ");
  const first = vs[0], lastV = vs[vs.length - 1];
  const col = lastV >= first ? "var(--up)" : "var(--dn)";
  /* área em degradê (chAreaGrad, charts.js): id único por render, senão dois
     gráficos na mesma tela dividiriam o mesmo <defs> */
  const g = chGradId("eq");
  return `
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <defs>${chAreaGrad(g, col, 0.3)}</defs>
      <polygon points="${x(t0)},${H - P} ${line} ${x(t1)},${H - P}" fill="url(#${g})"/>
      <polyline points="${line}" fill="none" stroke="${col}" stroke-width="2"
        stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="${x(t1)}" cy="${y(lastV)}" r="6" fill="${col}" opacity=".22"/>
      <circle cx="${x(t1)}" cy="${y(lastV)}" r="3" fill="${col}"/>
    </svg>
    <div class="eq-legend">
      <span>${hmReal(t0)} → ${hmReal(t1)}</span>
      <span>min ${fmt(lo)} · max ${fmt(hi)}</span>
      <span class="${clsPnl(lastV - first)}">${fmt(lastV)}</span>
    </div>`;
}

function renderDay(day) {
  if (!day) return;
  $("day-date").textContent = day.date || "—";
  $("eq-chart").innerHTML = eqSvg(day.equity_curve);

  const chips = (list) => list.map((b) => `
    <span class="chip">
      <b>${b.ccy}</b>
      <i class="side-${b.dir}">${b.dir === "buy" ? "▲" : "▼"}</i>
      <span class="${clsPnl(b.pnl)}">${signed(b.pnl)}</span>
      <em>${b.pairs}p</em>
    </span>`).join("");
  const parts = [];
  if ((day.baskets_open || []).length) parts.push(`<div class="bk-row"><label>Abertas</label>${chips(day.baskets_open)}</div>`);
  if ((day.baskets_closed || []).length) parts.push(`<div class="bk-row"><label>Fechadas</label>${chips(day.baskets_closed)}</div>`);
  $("baskets").innerHTML = parts.join("") || `<div class="empty">Nenhuma cesta hoje.</div>`;

  const tot = $("day-total");
  tot.textContent = signed(day.closed_total);
  tot.className = clsPnl(day.closed_total);
  $("day-closed").innerHTML = (day.closed || []).length ? day.closed.map((d) => `
    <div class="pos">
      <span><span class="sym">${d.symbol}</span> <span class="side-${d.type}">${d.type === "buy" ? "▲ BUY" : "▼ SELL"}</span> ${fmt(d.volume, 2)}</span>
      <span class="sub2">${hmSrv(d.time)}</span>
      <span class="${clsPnl(d.profit)}">${signed(d.profit)}</span>
    </div>`).join("") : `<div class="empty">Nenhum fechamento hoje.</div>`;

  /* Custo avulso: comissão/swap que a corretora lança como deal próprio, sem
     símbolo. Não é trade, então não vira linha na lista acima — mas saiu do
     saldo. Sem esta linha o total dos fechados não explicaria o líquido, e o
     líquido é o que a mesa conta. Só aparece quando existe. */
  const ct = day.costs_total || 0;
  $("day-costs").innerHTML = ct
    ? `<div class="day-head sub"><label>Custos avulsos</label><b class="${clsPnl(ct)}">${signed(ct)}</b></div>
       <div class="day-head"><label>Líquido do dia</label><b class="${clsPnl(day.net_total)}">${signed(day.net_total)}</b></div>`
    : "";
}

/* ---------- render: CSS (linhas + gauges) ---------- */
const tlabel = (ts, spanS) => spanS > 3 * 86400
  ? `${p2(dSrv(ts).getUTCDate())}/${p2(dSrv(ts).getUTCMonth() + 1)}`
  : hmSrv(ts);

/* Gráfico navegável: SVG largo (px fixos por barra) dentro de um contêiner
   com scroll horizontal; separadores onde muda o período (dia/mês/ano).
   opts: {scrollId, H, PX, shiftPx, minW} — shiftPx = margem vazia à direita
   (o "chart shift" do MT5); as linhas de nível seguem até a margem. */
/* corta as barras sem histórico no início (t<=0): TF alto sem tantas barras.
   Sem NENHUMA barra válida (TF que o broker não cobre, ou histórico ainda
   baixando) devolve vazio — melhor a mensagem do que 500 linhas retas em 0. */
function cutLeadingEmpty(hist) {
  if (!hist || !hist.t) return { t: [], vals: {} };
  let from = 0;
  while (from < hist.t.length && !(hist.t[from] > 0)) from++;
  if (hist.t.length - from < 2) return { t: [], vals: {} };
  return {
    t: hist.t.slice(from),
    vals: Object.fromEntries(CCY_ORDER.map((c) => [c, (hist.vals[c] || []).slice(from)])),
  };
}

function cssChart(hist, box, smax, tfName, opts = {}) {
  if (!hist || !hist.t || hist.t.length < 2 || !hist.vals) return "";
  hist = cutLeadingEmpty(hist);
  const n = hist.t.length;
  if (n < 2) return "";   // TF sem nenhuma barra válida -> mensagem (chartOrEmpty)
  const H = opts.H || 170, PX = opts.PX || cssPxPerBar, P = 4, FOOT = 16;
  const shift = Math.max(0, opts.shiftPx || 0);
  const dataW = Math.max(opts.minW || 540, n * PX);   // largura só dos dados
  const W = dataW + shift;                             // + margem vazia à direita
  const x = (j) => (P + (dataW - 2 * P) * j / (n - 1)).toFixed(1);
  const y = (v) => (P + (H - FOOT - 2 * P) * (1 - (Math.max(-smax, Math.min(smax, v)) / smax + 1) / 2)).toFixed(1);
  const yB0 = y(box), yB1 = y(-box), yMid = y(0), yBot = H - FOOT;
  // nível de exaustão ±0.5 pontilhado (espelha o InpExtLevel do indicador)
  const ext = 0.5;
  const extLines = ext < smax
    ? `<line x1="0" y1="${y(ext)}" x2="${W}" y2="${y(ext)}" stroke="var(--line-2)" stroke-dasharray="1 3" opacity=".75"/>` +
      `<line x1="0" y1="${y(-ext)}" x2="${W}" y2="${y(-ext)}" stroke="var(--line-2)" stroke-dasharray="1 3" opacity=".75"/>`
    : "";

  // Separadores. Intraday (H4/H1/M30/M15…) marcam ABERTURA DE MERCADO:
  //   (a) toda barra depois de um GAP — o mercado esteve fechado (fim de semana,
  //       feriado), então a barra seguinte é, por definição, uma reabertura;
  //   (b) a virada do dia operacional do broker, com os candles de DOMINGO
  //       contando como segunda (addSundayToMonday do MT5) — sem isso, em broker
  //       que entrega domingo, a linha da segunda cai HORAS depois da abertura
  //       real da semana (e ainda sobra uma linha "domingo").
  // D1/W1 = mês, MN = ano (lá a virada de período é a própria barra).
  const unit = tfName === "MN" ? "y" : (tfName === "D1" || tfName === "W1") ? "m" : "d";
  const opDate = (ts) => {
    const d = dOp(ts);
    return d.getUTCDay() === 0 ? dOp(ts + 86400) : d;   // domingo -> pregão de segunda
  };
  const key = (ts) => {
    const d = unit === "d" ? opDate(ts) : dOp(ts);
    return unit === "y" ? d.getUTCFullYear()
      : unit === "m" ? d.getUTCFullYear() * 12 + d.getUTCMonth()
      : d.getUTCFullYear() * 10000 + d.getUTCMonth() * 100 + d.getUTCDate();
  };
  // intraday: rótulo no MESMO fuso do cursor/legenda (dSrv), pra o "17:00" da
  // linha bater com o que o cursor mostra naquele ponto
  const seplabel = (ts, withTime) => {
    if (unit === "y") return String(dOp(ts).getUTCFullYear());
    if (unit === "m") { const d = dOp(ts); return `${p2(d.getUTCMonth() + 1)}/${String(d.getUTCFullYear()).slice(2)}`; }
    const d = dSrv(ts);
    const dm = `${p2(d.getUTCDate())}/${p2(d.getUTCMonth() + 1)}`;
    return withTime ? `${dm} ${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}` : dm;
  };

  // passo típico do TF = menor distância entre barras (o gap do fim de semana é maior)
  let step = Infinity;
  for (let j = 1; j < n; j++) { const dt = hist.t[j] - hist.t[j - 1]; if (dt > 0 && dt < step) step = dt; }
  const sepIdx = [];
  for (let j = 1; j < n; j++) {
    const gap = unit === "d" && step !== Infinity && (hist.t[j] - hist.t[j - 1]) > step * 1.5;
    if (gap || key(hist.t[j]) !== key(hist.t[j - 1])) sepIdx.push(j);
  }
  // hora no rótulo só se as linhas estiverem folgadas; rótulo pulado se colidir
  const xNum = (j) => P + (dataW - 2 * P) * j / (n - 1);
  // A linha vai na BORDA entre a última barra do período anterior e a primeira do
  // novo — é onde o MT5 desenha o separador. Desenhar em cima do ponto da barra
  // (o centro) jogava a linha meia barra pra direita, parecendo "atrasada".
  const xSep = (j) => (j > 0 ? (xNum(j) + xNum(j - 1)) / 2 : xNum(j));
  let minSpace = dataW;
  for (let i = 1; i < sepIdx.length; i++) minSpace = Math.min(minSpace, xSep(sepIdx[i]) - xSep(sepIdx[i - 1]));
  const withTime = unit === "d" && minSpace >= 74;
  let seps = "", lastLx = -1e9;
  for (const j of sepIdx) {
    const xv = xSep(j), xs = xv.toFixed(1);
    seps += `<line x1="${xs}" y1="0" x2="${xs}" y2="${yBot}" stroke="var(--line-2)" stroke-dasharray="2 4"/>`;
    const txt = seplabel(hist.t[j], withTime);
    const need = txt.length * 5.6 + 6;
    if (xv - lastLx >= need) {
      seps += `<text x="${xs}" y="${H - 4}" fill="var(--mut)" font-size="9" font-family="monospace" text-anchor="middle">${txt}</text>`;
      lastLx = xv;
    }
  }

  // replay (estilo MT5): desenha só até o playhead e marca o instante
  const upto = (opts.upto == null) ? n - 1 : Math.max(0, Math.min(n - 1, opts.upto));
  let lines = "";
  for (const c of CCY_ORDER) {
    if (opts.hidden && opts.hidden.has(c)) continue;   // isolamento (tela cheia)
    const s = hist.vals[c];
    if (!s || s.length !== n) continue;
    const pts = [];
    for (let j = 0; j <= upto; j++) pts.push(`${x(j)},${y(s[j])}`);
    lines += `<polyline points="${pts.join(" ")}" fill="none" stroke="${CCY_COLORS[c]}" stroke-width="1.5" opacity=".92"/>`;
  }
  const marker = (opts.upto != null && upto < n - 1)
    ? `<line x1="${x(upto)}" y1="0" x2="${x(upto)}" y2="${yBot}" stroke="var(--warn)" stroke-width="1.2" stroke-dasharray="4 3"/>`
    : "";
  const sid = opts.scrollId || "css-scroll";
  // contexto p/ o cursor (crosshair): mapear pointer -> barra -> data/hora + valores
  cssCurCtx[sid] = { n, P, dataW, H, FOOT, smax, t: hist.t, vals: hist.vals, tf: tfName, hidden: opts.hidden };
  return `
    <div class="css-scroll${cssCursorOn ? " cursoron" : ""}" id="${sid}">
      <svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
        <rect x="0" y="${yB0}" width="${W}" height="${(yB1 - yB0).toFixed(1)}" fill="var(--boxzone)"/>
        <line x1="0" y1="${yB0}" x2="${W}" y2="${yB0}" stroke="var(--line-2)" stroke-dasharray="3 3"/>
        <line x1="0" y1="${yB1}" x2="${W}" y2="${yB1}" stroke="var(--line-2)" stroke-dasharray="3 3"/>
        <line x1="0" y1="${yMid}" x2="${W}" y2="${yMid}" stroke="var(--line-2)"/>
        ${extLines}${seps}${lines}${marker}
        <g class="css-cur" id="${sid}-cur"></g>
      </svg>
    </div>
    <div class="eq-legend">
      <span>${hmSrv(hist.t[0])} → ${hmSrv(hist.t[n - 1])}</span>
      <span>${n} barras · box ±${fmt(box, 2)}</span>
    </div>`;
}

/* largura útil do gráfico inline = a do card, menos a margem à direita.
   Vira o `minW` (piso da área de dados), então o SVG acompanha a coluna em vez
   de ficar preso nos 540px e sobrar card vazio na direita no desktop. */
const cssInlineW = () => Math.max(540, ($("css-chart").clientWidth || 0) - cssShiftPx);

/* sem série no TF (broker sem histórico ou download ainda rodando) */
const chartOrEmpty = (html, tf) => html ||
  `<div class="empty">Sem histórico suficiente no ${tf} — o MT5 ainda pode estar
   baixando as barras desse timeframe.</div>`;

/* margem à direita (chart shift) e estado de tela cheia */
let cssShiftPx = parseInt(localStorage.getItem("css_shift") || "0", 10) || 0;
let cssPxPerBar = parseInt(localStorage.getItem("css_px") || "8", 10) || 8;  // escala horizontal
let cssFs = false, cssFsRotate = null;   // null = automático (gira se retrato)
let cssTfList = [];   // TFs disponíveis (preenchido em renderCSS; usado na tela cheia)
/* moedas ocultas na TELA CHEIA (filtro de isolamento; não afeta o card inline) */
let cssFsHidden = new Set(
  (JSON.parse(localStorage.getItem("css_fs_hidden") || "[]") || []).filter((c) => CCY_ORDER.includes(c)));
const saveCssHidden = () => localStorage.setItem("css_fs_hidden", JSON.stringify([...cssFsHidden]));
let cssFsPanelMin = localStorage.getItem("css_fs_panel_min") === "1";   // painel TF/moedas minimizado?
/* cursor (crosshair): mostra data/hora + valores da barra sob o dedo/mouse */
let cssCursorOn = localStorage.getItem("css_cursor") === "1";
const cssCurCtx = {};   // por scrollId: {n,P,dataW,H,FOOT,smax,t,vals,tf,hidden}
/* replay (estilo MT5): congela a tela num instante passado. 0 = ao vivo. */
let cssReplayTime = 0;
const REPLAY_STEP = 10;   // passo do « / » (barras)

/* preserva a posição de rolagem entre re-renders (encostado à direita = segue) */
const cssScroll = { inline: { left: null, pin: true, tf: "" }, fs: { left: null, pin: true, tf: "" } };
function keepScroll(elId, key, tf) {
  const el = $(elId);
  if (!el) return;
  const st = cssScroll[key];
  if (tf !== st.tf) { st.tf = tf; st.pin = true; st.left = null; }
  el.scrollLeft = st.pin ? el.scrollWidth : (st.left ?? el.scrollWidth);
  el.addEventListener("scroll", () => {
    st.left = el.scrollLeft;
    st.pin = el.scrollLeft + el.clientWidth >= el.scrollWidth - 8;
  }, { passive: true });
}

/* tela cheia: mede a ÁREA DO MEIO (stage entre as faixas), não a janela toda;
   no retrato gira 90° pra ganhar o eixo maior (feel do MT5) */
function fsDims() {
  const st = $("chart-fs-stage");
  const W = (st && st.clientWidth) || window.innerWidth;
  const H = (st && st.clientHeight) || window.innerHeight;
  const rot = cssFsRotate === null ? (W < H) : cssFsRotate;
  return rot ? { rot, L: H, S: W } : { rot, L: W, S: H };
}
function renderCssFs(hist, box, smax, upto) {
  const inner = $("chart-fs-inner");
  if (!inner) return;
  // popula a FAIXA DE CIMA primeiro, pra o stage do meio já ter o tamanho final
  tfTabs($("fs-tabs"), cssTfList, cssTf, pickCssTf);   // trocar TF sem sair da tela cheia
  ccyLegend($("fs-legend"));                            // isolar moedas
  applyFsPanel();                                       // estado minimizado/aberto
  const { rot, L, S } = fsDims();                       // mede o stage (após as faixas)
  inner.className = "chart-fs-inner" + (rot ? " rot" : "");
  inner.style.width = L + "px";
  inner.style.height = S + "px";
  inner.innerHTML = chartOrEmpty(cssChart(hist, box, smax, cssTf,
    { scrollId: "css-scroll-fs", H: S, minW: L, shiftPx: cssShiftPx, hidden: cssFsHidden, upto }), cssTf);
  attachCursor("css-scroll-fs");                        // crosshair na tela cheia
  if (upto != null) scrollToMarker("css-scroll-fs", upto);
  else keepScroll("css-scroll-fs", "fs", cssTf + "|fs");
}
function applyFsPanel() {
  const p = $("fs-panel"); if (!p) return;
  p.classList.toggle("min", cssFsPanelMin);
  const b = $("fs-panel-toggle");
  if (b) {
    b.textContent = cssFsPanelMin ? "TF" : "–";
    b.title = cssFsPanelMin ? "mostrar TF e moedas" : "minimizar painel";
  }
}
function toggleFsPanel() {
  cssFsPanelMin = !cssFsPanelMin;
  localStorage.setItem("css_fs_panel_min", cssFsPanelMin ? "1" : "0");
  applyFsPanel();
  // no mobile o corpo abre numa linha própria: a faixa muda de altura, então o
  // gráfico do meio precisa ser remedido/redesenhado pro novo stage
  if (cssFs) render(last);
}
function openCssFs() {
  cssFs = true;
  $("chart-fs").classList.add("on");
  document.body.style.overflow = "hidden";
  window.addEventListener("resize", onFsResize);
  render(last);
}
function closeCssFs() {
  cssFs = false;
  $("chart-fs").classList.remove("on");
  document.body.style.overflow = "";
  window.removeEventListener("resize", onFsResize);
}
function onFsResize() { if (cssFs) render(last); }
function setCssShift(px) {
  cssShiftPx = Math.max(0, Math.min(1400, px));
  localStorage.setItem("css_shift", String(cssShiftPx));
  render(last);
}
function setCssPx(px) {
  cssPxPerBar = Math.max(2, Math.min(40, px));
  localStorage.setItem("css_px", String(cssPxPerBar));
  render(last);
}
const zoomOut = () => setCssPx(Math.round(cssPxPerBar / 1.4));
const zoomIn = () => setCssPx(Math.round(cssPxPerBar * 1.4));
function initCssControls() {
  $("css-zoom-out").onclick = zoomOut;
  $("css-zoom-in").onclick = zoomIn;
  $("css-shift-dec").onclick = () => setCssShift(cssShiftPx - 40);
  $("css-shift-inc").onclick = () => setCssShift(cssShiftPx + 40);
  $("css-fs").onclick = openCssFs;
  $("css-cursor").onclick = toggleCursor;
  $("fs-cursor").onclick = toggleCursor;
  // replay (estilo MT5): « ‹ LIVE › » — mesma lógica inline e tela cheia
  const rpWire = (bb, b, live, f, ff) => {
    $(bb).onclick = () => replayStep(-REPLAY_STEP);
    $(b).onclick = () => replayStep(-1);
    $(live).onclick = replayLive;
    $(f).onclick = () => replayStep(1);
    $(ff).onclick = () => replayStep(REPLAY_STEP);
  };
  rpWire("rp-bb", "rp-b", "rp-live", "rp-f", "rp-ff");
  rpWire("fsrp-bb", "fsrp-b", "fsrp-live", "fsrp-f", "fsrp-ff");
  $("fs-zoom-out").onclick = zoomOut;
  $("fs-zoom-in").onclick = zoomIn;
  $("fs-shift-dec").onclick = () => setCssShift(cssShiftPx - 40);
  $("fs-shift-inc").onclick = () => setCssShift(cssShiftPx + 40);
  $("fs-close").onclick = closeCssFs;
  $("fs-panel-toggle").onclick = toggleFsPanel;
  $("fs-rotate").onclick = () => {
    const cur = cssFsRotate === null ? (window.innerWidth < window.innerHeight) : cssFsRotate;
    cssFsRotate = !cur;
    render(last);
  };
}

/* troca de timeframe (compartilhado inline + tela cheia) */
function pickCssTf(tf) { cssTf = tf; localStorage.setItem("css_tf", tf); render(last); }

/* isolar moedas na tela cheia (espelha gHide/RESET do indicador MT5):
   com todas visíveis, 1 toque ISOLA a moeda; toque na isolada volta todas;
   nas demais, alterna a moeda no subconjunto (nunca deixa tudo oculto). */
function toggleCcy(c) {
  const isAll = cssFsHidden.size === 0;
  const onlyThis = cssFsHidden.size === CCY_ORDER.length - 1 && !cssFsHidden.has(c);
  if (isAll) cssFsHidden = new Set(CCY_ORDER.filter((x) => x !== c));
  else if (onlyThis) cssFsHidden.clear();
  else {
    if (cssFsHidden.has(c)) cssFsHidden.delete(c); else cssFsHidden.add(c);
    if (cssFsHidden.size >= CCY_ORDER.length) cssFsHidden.clear();   // nunca tudo oculto
  }
  saveCssHidden();
  render(last);
}
function resetCcy() { cssFsHidden.clear(); saveCssHidden(); render(last); }

/* legenda de moedas clicável (chips): reflete o filtro de isolamento */
function ccyLegend(el) {
  if (!el) return;
  el.innerHTML = "";
  CCY_ORDER.forEach((c) => {
    const b = document.createElement("button");
    b.className = "ccy-chip" + (cssFsHidden.has(c) ? " off" : "");
    b.innerHTML = `<i style="background:${CCY_COLORS[c]}"></i>${c}`;
    b.onclick = () => toggleCcy(c);
    el.appendChild(b);
  });
  const r = document.createElement("button");
  r.className = "ccy-chip reset" + (cssFsHidden.size === 0 ? " on" : "");
  r.textContent = "todas";
  r.onclick = resetCcy;
  el.appendChild(r);
}

/* ---------- cursor (crosshair) do gráfico CSS ---------- */
/* data/hora da barra, formato por TF: intraday = data+hora; D1/W1 = data; MN = mês/ano */
function cursorFmt(ts, tf) {
  const d = dSrv(ts);
  const dd = p2(d.getUTCDate()), mm = p2(d.getUTCMonth() + 1);
  const yy = String(d.getUTCFullYear()).slice(2);
  const hm = `${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}`;
  if (tf === "MN") return `${mm}/${d.getUTCFullYear()}`;
  if (tf === "W1" || tf === "D1") return `${dd}/${mm}/${yy}`;
  return `${dd}/${mm} ${hm}`;
}
function updCursorBtns() {
  ["css-cursor", "fs-cursor"].forEach((id) => { const b = $(id); if (b) b.classList.toggle("on", cssCursorOn); });
}
function toggleCursor() {
  cssCursorOn = !cssCursorOn;
  localStorage.setItem("css_cursor", cssCursorOn ? "1" : "0");
  render(last);
}
/* liga o crosshair no chart de id `sid`: pointer -> barra -> linha vertical +
   pontos nas moedas + leitura (data/hora + valores). Re-liga a cada render. */
function attachCursor(sid) {
  const el = $(sid);
  if (!el) return;
  el.classList.toggle("cursoron", cssCursorOn);
  const svg = el.querySelector("svg"), g = $(sid + "-cur"), read = $("css-cursor-read"), ctx = cssCurCtx[sid];
  if (!svg || !g) return;
  const hide = () => { g.innerHTML = ""; if (read) read.hidden = true; };
  if (!cssCursorOn || !ctx) {
    hide();
    el.onpointerdown = el.onpointermove = el.onpointerup = el.onpointerleave = null;
    return;
  }
  const xOf = (j) => ctx.P + (ctx.dataW - 2 * ctx.P) * j / (ctx.n - 1);
  const yOf = (v) => ctx.P + (ctx.H - ctx.FOOT - 2 * ctx.P) * (1 - (Math.max(-ctx.smax, Math.min(ctx.smax, v)) / ctx.smax + 1) / 2);
  // CTM do svg mapeia tela -> viewBox mesmo com a tela cheia girada
  const jFrom = (cx, cy) => {
    const m = svg.getScreenCTM(); if (!m) return null;
    const pt = new DOMPoint(cx, cy).matrixTransform(m.inverse());
    const j = Math.round((pt.x - ctx.P) / ((ctx.dataW - 2 * ctx.P) || 1) * (ctx.n - 1));
    return Math.max(0, Math.min(ctx.n - 1, j));
  };
  const draw = (j) => {
    if (j == null) return;
    const xs = xOf(j).toFixed(1);
    let dots = "";
    const rows = [];
    for (const c of CCY_ORDER) {
      if (ctx.hidden && ctx.hidden.has(c)) continue;   // isolamento: só as destacadas
      const arr = ctx.vals[c]; if (!arr) continue;
      const v = arr[j]; if (v == null) continue;
      dots += `<circle cx="${xs}" cy="${yOf(v).toFixed(1)}" r="2.6" fill="${CCY_COLORS[c]}"/>`;
      rows.push({ c, v });
    }
    g.innerHTML = `<line x1="${xs}" y1="0" x2="${xs}" y2="${(ctx.H - ctx.FOOT).toFixed(1)}" stroke="var(--text)" stroke-width="1" opacity=".65"/>${dots}`;
    if (read) {
      read.hidden = false;
      const vals = rows.sort((a, b) => b.v - a.v)
        .map(({ c, v }) => `<span style="color:${CCY_COLORS[c]}">${c} ${signed(v, 2)}</span>`).join("");
      read.innerHTML = `<b>${cursorFmt(ctx.t[j], ctx.tf)}</b><span class="cvals">${vals}</span>`;
    }
  };
  const onMove = (e) => draw(jFrom(e.clientX, e.clientY));
  el.onpointerdown = onMove;
  el.onpointermove = onMove;
  el.onpointerleave = hide;
  el.onpointerup = (e) => { if (e.pointerType !== "mouse") hide(); };
}

/* ---------- replay (estilo MT5) do gráfico CSS ---------- */
/* índice do playhead no hist trimmado (maior barra com t <= cssReplayTime) */
function replayIdx(t) {
  if (!cssReplayTime || !t || t.length < 2) return null;
  let j = 0;
  for (let k = 0; k < t.length; k++) if (t[k] > 0 && t[k] <= cssReplayTime) j = k;
  return j;
}
function replayStep(deltaBars) {
  const ctx = cssCurCtx["css-scroll"] || cssCurCtx["css-scroll-fs"];
  const t = ctx && ctx.t;
  if (!t || t.length < 2) return;
  let j = cssReplayTime ? (replayIdx(t) ?? t.length - 1) : t.length - 1;
  j = Math.max(0, Math.min(t.length - 1, j + deltaBars));
  cssReplayTime = (j >= t.length - 1) ? 0 : t[j];   // chegou no fim => volta ao vivo
  render(last);
}
function replayLive() { cssReplayTime = 0; render(last); }
function updReplay(t, pj) {
  const live = !cssReplayTime;
  ["rp-live", "fsrp-live"].forEach((id) => { const b = $(id); if (b) b.classList.toggle("on", live); });
  const at = (pj != null && t) ? cursorFmt(t[pj], cssTf) : "ao vivo";
  ["rp-at", "fsrp-at"].forEach((id) => { const e = $(id); if (e) { e.textContent = at; e.classList.toggle("live", live); } });
}
/* segue o playhead: centraliza o marcador na viewport do chart */
function scrollToMarker(sid, pj) {
  const el = $(sid), ctx = cssCurCtx[sid];
  if (!el || !ctx || pj == null) return;
  const mx = ctx.P + (ctx.dataW - 2 * ctx.P) * pj / (ctx.n - 1);
  el.scrollLeft = Math.max(0, mx - el.clientWidth / 2);
}

function renderCSS(src) {
  $("css-meta").innerHTML = metaLine(src, "CSS");
  const data = src && src.data;
  if (!data) { $("css-rows").innerHTML = `<div class="empty">Aguardando css_state.json…</div>`; return; }

  const tfs = data.tfs.map((t) => t.tf);
  if (!tfs.includes(cssTf)) cssTf = tfs[0];
  cssTfList = tfs;
  tfTabs($("css-tabs"), tfs, cssTf, pickCssTf);

  const block = data.tfs.find((t) => t.tf === cssTf);
  const box = data.box || 0.2;
  const smax = data.scale_max || 1.0;
  // replay: hist trimmado + índice do playhead (pj); congela linhas/painel nele
  const dHist = cutLeadingEmpty(block.hist);
  const pj = cssReplayTime ? replayIdx(dHist.t) : null;
  // o gráfico ocupa a largura do card (no desktop de 2 colunas ele é bem mais
  // largo que os 540px de piso); passar do que cabe continua rolando na horizontal
  $("css-chart").innerHTML = chartOrEmpty(
    cssChart(dHist, box, smax, cssTf,
      { shiftPx: cssShiftPx, upto: pj, minW: cssInlineW() }), cssTf);
  attachCursor("css-scroll");
  updCursorBtns();
  if (pj != null) scrollToMarker("css-scroll", pj); else keepScroll("css-scroll", "inline", cssTf);
  if (cssFs) renderCssFs(dHist, box, smax, pj);
  updReplay(dHist.t, pj);
  // valores/direção do painel: no replay vêm da barra congelada; ao vivo, do export
  const rowVal = (c) => (pj != null ? (dHist.vals[c] ? dHist.vals[c][pj] : 0) : (block.vals[c] ?? 0));
  const rowDir = (c) => {
    if (pj == null) return (block.dir || {})[c] ?? 0;
    const s = dHist.vals[c]; if (!s) return 0;
    const d = s[pj] - s[Math.max(0, pj - 3)];   // k=3 (mesma ideia do PhaseDir)
    return d > 0 ? 1 : d < 0 ? -1 : 0;
  };
  const rows = CCY_ORDER
    .map((c) => ({ c, v: rowVal(c) ?? 0, d: rowDir(c) }))
    .sort((a, b) => b.v - a.v);

  $("css-rows").innerHTML = rows.map(({ c, v, d }) => {
    const half = 50;
    const pct = Math.max(-1, Math.min(1, v / smax)) * half;
    const boxPct = (box / smax) * half;
    const inBox = Math.abs(v) <= box;
    const fill = pct >= 0
      ? `left:50%;width:${pct}%`
      : `left:${50 + pct}%;width:${-pct}%`;
    const arrow = d > 0 ? "↑" : d < 0 ? "↓" : "·";
    return `
      <div class="ccy-row">
        <span class="code" style="color:${CCY_COLORS[c]}">${c}</span>
        <div class="gauge">
          <div class="track"></div>
          <div class="boxzone" style="left:${50 - boxPct}%;width:${2 * boxPct}%"></div>
          <div class="mid"></div>
          <div class="fill ${v >= 0 ? "pos" : "neg"} ${inBox ? "inbox" : ""}" style="${fill}"></div>
        </div>
        <span class="val ${inBox ? "" : cls(v)}">${signed(v, 2)}</span>
        <span class="arrow ${cls(d)}">${arrow}</span>
      </div>`;
  }).join("");
}

/* ---------- render: IFM ---------- */
function renderIFM(src) {
  const data = src && src.data;
  if (!data) {
    $("ifm-active").innerHTML = `<div class="empty">Aguardando ifm_state.json…</div>`;
    $("ifm-rows").innerHTML = "";
    return;
  }

  const a = data.active || {};
  const gr = a.rank >= (data.gate_rank ?? 60);
  const gc = a.conf >= (data.gate_conf ?? 50);
  $("ifm-active").innerHTML = `
    <span class="sym">${a.sym || "—"}</span>
    <span><label>IFM</label>${fmt(a.ifm, 1)}</span>
    <span class="${gr ? "gate-ok" : ""}"><label>Rank</label>${fmt(a.rank, 0)}</span>
    <span class="${gc ? "gate-ok" : ""}"><label>Conf</label>${fmt(a.conf, 0)}</span>`;

  const tfs = data.tfs.map((t) => t.tf);
  if (!tfs.includes(ifmTf)) ifmTf = tfs[0];
  tfTabs($("ifm-tabs"), tfs, ifmTf, (tf) => { ifmTf = tf; localStorage.setItem("ifm_tf", tf); render(last); });

  const block = data.tfs.find((t) => t.tf === ifmTf);
  const rows = CCY_ORDER
    .map((c) => ({ c, v: block.vals[c] ?? 50 }))
    .sort((a2, b) => b.v - a2.v);

  $("ifm-rows").innerHTML = rows.map(({ c, v }) => {
    const col = v >= 55 ? "var(--up)" : v <= 45 ? "var(--dn)" : "var(--mut)";
    return `
      <div class="ifm-row">
        <span class="code" style="color:${CCY_COLORS[c]}">${c}</span>
        <div class="bar"><i style="width:${Math.max(2, Math.min(100, v))}%;background:${col}"></i></div>
        <span class="val">${fmt(v, 1)}</span>
      </div>`;
  }).join("");

  renderMetrics(data);
}

/* ---------- render: métricas-Z (IFM) ---------- */
const metNum = (v, d, sign = true) => (v == null ? "—" : (sign && v > 0 ? "+" : "") + fmt(v, d));
const metCls = (v) => (v == null ? "nd" : v >= 0 ? "up" : "dn");

function renderMetrics(data) {
  const m = data && data.metrics;
  const wrap = $("met-wrap");
  if (!m || !m.tfs || !m.tfs.length) { wrap.style.display = "none"; return; }
  wrap.style.display = "";

  const tfs = m.tfs.map((t) => t.tf);
  if (!tfs.includes(metTf)) metTf = tfs.includes("M30") ? "M30" : tfs[0];
  tfTabs($("met-tabs"), tfs, metTf, (tf) => { metTf = tf; localStorage.setItem("met_tf", tf); render(last); });

  const blk = m.tfs.find((t) => t.tf === metTf);
  const thr = m.thr || { zs: 1, zvel: 2, cesta: 5 };
  const cut = m.score_cut ?? 3.4;
  const rows = CCY_ORDER
    .map((c) => ({ c, r: (blk.rows || {})[c] || {}, g: (m.by_ccy || {})[c] || {} }))
    .sort((a, b) => ((b.r.s ?? -1e9) - (a.r.s ?? -1e9)));

  $("met-body").innerHTML = rows.map(({ c, r, g }, i) => {
    const side = r.s == null ? 0 : Math.sign(r.s - 50);
    const rowCls = r.cand ? (side > 0 ? "met-cand-up" : "met-cand-dn")
      : r.alerta ? (blk.tarde ? "met-al-late" : side > 0 ? "met-al-up" : "met-al-dn") : "";
    const zvelCls = r.zvel != null && Math.abs(r.zvel) >= thr.zvel ? "gold" : metCls(r.zvel);
    const zhistCls = g.zhist != null && Math.abs(g.zhist) >= 2 ? "gold" : metCls(g.zhist);
    const zmovCls = g.leader ? "gold" : metCls(g.zmov);
    const acelArr = r.acel == null ? "" : r.acel >= 0 ? "↑" : "↓";
    const mtf = r.mtf == null ? "—"
      : (side >= 0 ? "▲".repeat(r.mtf) + "△".repeat(4 - r.mtf)
                   : "▼".repeat(r.mtf) + "▽".repeat(4 - r.mtf));
    const diaCls = g.consumo == null ? "nd"
      : g.consumo >= 75 ? "dn" : g.consumo >= 50 ? "gold" : g.consumo >= 25 ? "nd" : "up";
    return `
      <tr class="${rowCls}">
        <td class="rk">${i + 1}</td>
        <td class="ccy" style="color:${CCY_COLORS[c]}">${c}</td>
        <td class="${side > 0 ? "up" : side < 0 ? "dn" : "nd"}">${r.s == null ? "—" : fmt(r.s, 1) + (side >= 0 ? "▲" : "▼")}</td>
        <td class="${metCls(r.zs)}">${metNum(r.zs, 2)}</td>
        <td class="${metCls(r.vel)}">${metNum(r.vel, 1)}</td>
        <td class="${zvelCls}">${metNum(r.zvel, 2)}</td>
        <td class="${metCls(r.acel)}">${metNum(r.acel, 1)}${acelArr}</td>
        <td class="${zmovCls}">${g.leader && g.zmov != null ? "★" : ""}${metNum(g.zmov, 2)}</td>
        <td class="${zhistCls}">${metNum(g.zhist, 2)}</td>
        <td class="nd">${r.cesta == null ? "—" : `${r.cesta}/${g.cesta_tot ?? 7}`}</td>
        <td class="${r.veto ? "dn" : side > 0 ? "up" : side < 0 ? "dn" : "nd"}">${r.veto ? "✕ " : ""}${mtf}</td>
        <td class="${diaCls}">${g.consumo == null ? "—" : fmt(Math.min(g.consumo, 999), 0) + "%"}</td>
        <td class="${g.score != null && g.score >= cut ? "gold" : "nd"}">${metNum(g.score, 1, false)}</td>
      </tr>`;
  }).join("");
}

/* ---------- render: ATR ---------- */
function renderATR(src) {
  $("atr-meta").innerHTML = metaLine(src, "ATR");
  const data = src && src.data;
  if (!data) { $("atr-body").innerHTML = `<tr><td colspan="7" class="empty">Aguardando atr_state.json…</td></tr>`; return; }

  $("atr-tf").textContent = `${data.tf} · janelas ${data.windows}`;
  $("atr-body").innerHTML = data.rows.map((r) => {
    if (!r.ok) return `<tr><td>${r.sym}</td><td colspan="5">—</td><td><span class="badge nd">s/dados</span></td></tr>`;
    const b = r.status === "OK" ? "ok" : r.status === "APERTA" ? "aperta" : "esgot";
    return `
      <tr>
        <td>${r.sym}</td>
        <td>${fmt(r.orc, 2)}</td>
        <td>${fmt(r.andou, 2)}</td>
        <td>${fmt(r.saldo, 2)}</td>
        <td class="${cls(r.net)}">${signed(r.net, 2)}</td>
        <td>${fmt(r.pips, 0)}</td>
        <td><span class="badge ${b}">${r.status}</span></td>
      </tr>`;
  }).join("");
}
/* ---------- execução (fase 3): dry-run -> confirmação -> execute ---------- */
const ex = {
  ccy: "NZD", dir: "sell", rr: 2, risk: 1, tf: "D1",
  tpMode: "atr",        // atr = saldo do orçamento | manual = pips fixos
  tpPips: 30,           // alvo manual (pips), usado só com tpMode="manual"
  tpPct: 100,           // % do orçamento a buscar (só com tpMode="atr"); não mexe no risco
  sizeMode: "risk",     // risk = lote pelo risco% | money = lote pelo ganho alvo em $
  money: 300,           // ganho alvo da cesta (só com sizeMode="money"); risco = alvo/RR
  useSl: true,          // false = ordens SEM stop loss (perda ilimitada)
  maxRisk: 2,           // teto de risco% da conta; o /api/exec/status manda o real
  plan: null, kill: false, enabled: false,
};

/* ---- vocabulário visual do painel de execução ----
   Ícone é SVG inline com traço em `currentColor`, como os da navegação: segue
   o tema e a cor do estado do botão sem uma segunda folha de regras. `tone`
   pinta o botão LIGADO pela semântica (comprar=verde, vender/sem-SL=vermelho)
   em vez do azul do app — num painel que manda ordem, a cor do que está
   selecionado é informação, não enfeite. */
const exIcon = (d) => `<svg class="pick-i" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;

const EXI = {
  globo: exIcon(`<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17"/><path d="M12 3.5a14 14 0 010 17a14 14 0 010-17"/>`),
  sobe: exIcon(`<path d="M12 19V5"/><path d="M5 12l7-7 7 7"/>`),
  desce: exIcon(`<path d="M12 5v14"/><path d="M19 12l-7 7-7-7"/>`),
  alvo: exIcon(`<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3.5"/><path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3"/>`),
  regua: exIcon(`<rect x="2.5" y="8" width="19" height="8" rx="1.5"/><path d="M7 8v3.5M11 8v5M15 8v3.5M19 8v5"/>`),
  escudo: exIcon(`<path d="M12 3l7.5 3v6c0 4.2-3.2 7.4-7.5 8.4C7.7 19.4 4.5 16.2 4.5 12V6z"/><path d="M9 12l2 2 4-4"/>`),
  escudoOff: exIcon(`<path d="M12 3l7.5 3v6c0 4.2-3.2 7.4-7.5 8.4C7.7 19.4 4.5 16.2 4.5 12V6z"/><path d="M4 4l16 16"/>`),
  balanca: exIcon(`<path d="M12 4v16M7 20h10"/><path d="M4 9h16"/><path d="M4 9l-2.5 5h5zM20 9l-2.5 5h5z"/>`),
  setas: exIcon(`<path d="M7 20V4M7 4L4 7M7 4l3 3"/><path d="M17 4v16M17 20l-3-3M17 20l3-3"/>`),
  lote: exIcon(`<path d="M12 3l8.5 4.5L12 12 3.5 7.5z"/><path d="M3.5 12.5L12 17l8.5-4.5"/><path d="M3.5 16.5L12 21l8.5-4.5"/>`),
  pct: exIcon(`<path d="M19 5L5 19"/><circle cx="7.5" cy="7.5" r="2.6"/><circle cx="16.5" cy="16.5" r="2.6"/>`),
  cifra: exIcon(`<path d="M12 3v18"/><path d="M16.5 7.5c0-2-2-3.2-4.5-3.2S7.5 5.5 7.5 7.6s2 2.9 4.5 3.4 4.5 1.3 4.5 3.4-2 3.3-4.5 3.3-4.5-1.2-4.5-3.2"/>`),
  relogio: exIcon(`<circle cx="12" cy="12" r="8.5"/><path d="M12 6.5V12l3.5 2"/>`),
};

/* opts pode ser ["a","b"] ou [{v, txt, icon, tone}] — a forma curta continua
   valendo pra quem não precisa de ícone. */
function pickerRow(el, label, labelIcon, opts, get, set) {
  const cur = String(get());
  const botoes = opts.map((o) => {
    const v = typeof o === "object" ? o.v : o;
    const txt = typeof o === "object" ? o.txt : o;
    const ic = typeof o === "object" && o.icon ? o.icon : "";
    const tone = typeof o === "object" && o.tone ? ` tone-${o.tone}` : "";
    const on = String(v) === cur ? " on" : "";
    return `<button class="pick${tone}${on}" data-v="${v}">${ic}<span>${txt}</span></button>`;
  }).join("");
  /* os botões vão num contêiner próprio: soltos no flex da linha, ao quebrar
     eles voltavam pra coluna zero e passavam POR BAIXO do rótulo */
  el.innerHTML = `<label>${labelIcon || ""}${label}</label><div class="picks">${botoes}</div>`;
  el.querySelectorAll("button").forEach((b) => b.onclick = () => { set(b.dataset.v); renderExecPickers(); });
}

/* A moeda da cesta ganha linha própria: são oito opções, e espremidas na
   mesma linha do rótulo elas quebravam em duas fileiras desalinhadas. Cada
   chip leva a BOLINHA da moeda — a mesma cor que a moeda tem no gráfico do
   CSS e no IFM (`--c-USD`…), então o olho já associa sem ler. */
function ccyPicker(el, get, set) {
  const cur = get();
  el.innerHTML = `<label>${EXI.globo}Moeda</label>` +
    `<div class="picks"><div class="ccy-pick-grid">` + CCY_ORDER.map((c) =>
      `<button class="ccy-pick${c === cur ? " on" : ""}" data-v="${c}" style="--cc:var(--c-${c})">
         <i></i><span>${c}</span>
       </button>`).join("") + `</div></div>`;
  el.querySelectorAll("button").forEach((b) => b.onclick = () => { set(b.dataset.v); renderExecPickers(); });
}

/* ---- slider ----
   `<input type="range">` e não um arrastar feito à mão: ele já vem com toque,
   teclado e leitor de tela de graça, e num PWA de iPhone isso importa.

   Escala LINEAR quando a faixa é curta (1–100% do orçamento, 0,05–2% de
   risco). Para o ganho em dinheiro, que vai de 1 a 1.000.000, linear não
   serve: os valores que se usa de verdade (100, 300, 1000) caberiam nos
   primeiros pixels da barra. Aí a régua é LOGARÍTMICA — cada pedaço da barra
   vale a mesma PROPORÇÃO, não a mesma quantia — e o valor é arredondado para
   um passo bonito, senão arrastar devolveria 317,4. */
const SLIDER_POS = 1000;   // resolução do <input> na escala log
const clampN = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/* passo que acompanha a ordem de grandeza: 5 em 5 perto de 100, 500 em 500
   perto de 100 mil. Sem isso o número do log sai com casas decimais aleatórias. */
function passoBonito(v) {
  const passo = v < 10 ? 1 : v < 100 ? 5 : v < 1000 ? 10 : v < 10000 ? 50 : v < 100000 ? 500 : 5000;
  return Math.round(v / passo) * passo;
}

function escalaLog(sl) {
  const l0 = Math.log(sl.min), l1 = Math.log(sl.max);
  return {
    toPos: (v) => Math.round(SLIDER_POS * (Math.log(clampN(v, sl.min, sl.max)) - l0) / (l1 - l0)),
    toVal: (p) => clampN(passoBonito(Math.exp(l0 + (p / SLIDER_POS) * (l1 - l0))), sl.min, sl.max),
  };
}

/* linha "slider + input numérico + atalhos" (alvo manual em pips, % do
   orçamento, risco, ganho alvo).
   O conteúdo é montado UMA vez: os pickers reescrevem o innerHTML das outras
   linhas a cada re-render e isso faria o input perder o foco enquanto digita. */
function markPresets(row, get) {
  row.querySelectorAll("button").forEach((b) =>
    b.classList.toggle("on", parseFloat(b.dataset.v) === get()));
}

function numRow(id, label, labelIcon, presets, get, set, min, max, unit = "", hint = null, sl = null) {
  const row = $(id);
  const log = sl && sl.log ? escalaLog(sl) : null;
  const fmtLim = (v) => (sl && sl.fmtLim ? sl.fmtLim(v) : `${v}${unit}`);

  // `hint()` é reavaliado a cada tecla/arrasto (ex.: "risco ≈ 150" no ganho alvo)
  const paint = () => {
    markPresets(row, get);
    const h = row.querySelector(".hint");
    if (h) h.textContent = hint ? hint() : "";
    const rng = row.querySelector(".rng");
    if (!rng) return;
    /* a faixa é reaplicada a cada pintura de propósito: o teto de risco chega
       do /api/exec/status DEPOIS do primeiro render, e a linha já foi montada */
    if (log) { rng.min = 0; rng.max = SLIDER_POS; rng.step = 1; }
    else { rng.min = sl.min; rng.max = sl.max; rng.step = sl.step; }
    row.querySelectorAll(".rng-lim")[0].textContent = fmtLim(sl.min);
    row.querySelectorAll(".rng-lim")[1].textContent = fmtLim(sl.max);
    const pos = log ? log.toPos(get()) : clampN(get() || sl.min, sl.min, sl.max);
    if (document.activeElement !== rng) rng.value = pos;
    const frac = (pos - Number(rng.min)) / (Number(rng.max) - Number(rng.min) || 1);
    // o preenchido do trilho é pintado por background-size (ver styles.css)
    rng.style.setProperty("--fill", `${(frac * 100).toFixed(1)}%`);
  };

  if (!row.dataset.built) {
    row.innerHTML = `<label>${labelIcon || ""}${label}</label><div class="picks">` +
      `<input class="num" type="number" inputmode="decimal" min="${min}" max="${max}" step="${sl && sl.step ? sl.step : 1}">` +
      presets.map((v) => `<button class="pick" data-v="${v}">${v}${unit}</button>`).join("") +
      (hint ? '<span class="unit hint"></span>' : "") +
      (sl ? `<div class="rng-wrap">
               <span class="rng-lim"></span>
               <input class="rng" type="range" aria-label="${label}">
               <span class="rng-lim"></span>
             </div>` : "") + `</div>`;
    row.dataset.built = "1";
    const inp = row.querySelector(".num");
    inp.oninput = () => { set(parseFloat(inp.value)); paint(); };
    row.querySelectorAll(".pick").forEach((b) => b.onclick = () => {
      set(parseFloat(b.dataset.v)); inp.value = get(); paint();
    });
    const rng = row.querySelector(".rng");
    if (rng) rng.oninput = () => {
      set(log ? log.toVal(Number(rng.value)) : parseFloat(rng.value));
      inp.value = get();
      paint();
    };
  }
  const inp = row.querySelector(".num");
  if (document.activeElement !== inp) inp.value = get();
  paint();
}

function renderExecPickers() {
  ccyPicker($("exec-ccy"), () => ex.ccy, (v) => ex.ccy = v);

  pickerRow($("exec-dir"), "Lado", EXI.setas, [
    { v: "sell", txt: "Vender", icon: EXI.desce, tone: "dn" },
    { v: "buy", txt: "Comprar", icon: EXI.sobe, tone: "up" },
  ], () => ex.dir, (v) => ex.dir = v);

  pickerRow($("exec-tp"), "Alvo", EXI.alvo, [
    { v: "atr", txt: "Orçamento", icon: EXI.alvo },
    { v: "manual", txt: "Manual", icon: EXI.regua },
  ], () => ex.tpMode, (v) => ex.tpMode = v);

  $("exec-tp-pips").hidden = ex.tpMode !== "manual";
  numRow("exec-tp-pips", "Pips", EXI.regua, [20, 30, 50, 100], () => ex.tpPips,
    (v) => ex.tpPips = v, 1, 20000, "", null,
    // a barra cobre a faixa que se usa de verdade; o campo continua aceitando
    // até 20000 (o limite do backend) para o caso raro
    { min: 5, max: 500, step: 5, fmtLim: (v) => `${v}p` });

  // fatia do orçamento a buscar: alvo mais curto, MESMO risco (SL=alvo/RR, lote sobe)
  $("exec-tp-pct").hidden = ex.tpMode !== "atr";
  numRow("exec-tp-pct", "% orç.", EXI.alvo, [25, 50, 75, 100], () => ex.tpPct,
    (v) => ex.tpPct = v, 1, 100, "%", null,
    { min: 1, max: 100, step: 1, fmtLim: (v) => `${v}%` });

  pickerRow($("exec-sl"), "Stop", EXI.escudo, [
    { v: "on", txt: "SL alvo/RR", icon: EXI.escudo, tone: "up" },
    { v: "off", txt: "SEM SL", icon: EXI.escudoOff, tone: "dn" },
  ], () => (ex.useSl ? "on" : "off"), (v) => ex.useSl = v === "on");
  // sem SL o RR/risco só dimensionam o lote (distância de referência)
  if (!ex.useSl) {
    $("exec-sl").querySelector(".picks")
      .insertAdjacentHTML("beforeend", '<span class="unit">RR/risco só dão o lote</span>');
  }

  pickerRow($("exec-rr"), "RR", EXI.balanca,
    [1, 1.5, 2, 3].map((o) => ({ v: o, txt: `${o}:1` })),
    () => ex.rr, (v) => ex.rr = parseFloat(v));

  // lote pelo risco% da conta OU pelo ganho que se quer buscar (risco = alvo/RR)
  pickerRow($("exec-size"), "Lote", EXI.lote, [
    { v: "risk", txt: "por risco", icon: EXI.pct },
    { v: "money", txt: "por ganho", icon: EXI.cifra },
  ], () => ex.sizeMode, (v) => ex.sizeMode = v);

  $("exec-risk").hidden = ex.sizeMode !== "risk";
  /* o teto é o do backend (`max_risk_pct`), não um número chutado aqui: ele
     clampa em silêncio, e uma barra que passasse do teto mentiria. Atalho
     acima do teto some pelo mesmo motivo. */
  const teto = ex.maxRisk;
  numRow("exec-risk", "Risco", EXI.pct,
    [0.25, 0.5, 1, 2].filter((v) => v <= teto),
    () => ex.risk, (v) => ex.risk = clampN(v, 0.05, teto), 0.05, teto, "%", null,
    { min: 0.05, max: teto, step: 0.05, fmtLim: (v) => `${fmt(v, 2)}%` });

  $("exec-money").hidden = ex.sizeMode !== "money";
  numRow("exec-money", "Ganho", EXI.cifra, [100, 300, 500, 1000], () => ex.money,
    (v) => ex.money = v, 1, 1000000, "",
    () => (ex.money > 0 ? `risco ≈ ${fmt(ex.money / ex.rr, 0)}` : ""),
    // log: numa régua linear os valores que se usa de verdade (100, 300, 1000)
    // ficariam todos no primeiro pixel da barra. E o teto da BARRA é 100 mil,
    // não o 1.000.000 que o backend aceita: com o limite lá em cima, metade do
    // curso caía numa faixa que ninguém arrasta. Assim o meio da barra é 1000,
    // que é o miolo do uso — e quem precisar de mais digita no campo.
    { min: 10, max: 100000, log: true, fmtLim: (v) => fmt(v, 0) });

  $("exec-tf").hidden = ex.tpMode !== "atr";        // sem orçamento, o TF não é usado
  pickerRow($("exec-tf"), "TF orç.", EXI.relogio, ["D1", "W1"],
    () => ex.tf, (v) => ex.tf = v);

  renderExecResumo();
}

/* Faixa de resumo no topo do card: repete em UMA linha o que os seletores
   dizem espalhados em nove. É só o que o usuário escolheu — nada de número
   calculado, que só existe depois do dry-run (e aí quem manda é o `renderPlan`). */
function renderExecResumo() {
  const el = $("exec-resumo");
  if (!el) return;
  const compra = ex.dir === "buy";
  const alvo = ex.tpMode === "manual"
    ? `${fmt(ex.tpPips, 0)} pips`
    : `orç. ${ex.tf}${ex.tpPct < 100 ? ` · ${fmt(ex.tpPct, 0)}%` : ""}`;
  const lote = ex.sizeMode === "risk" ? `risco ${ex.risk}%` : `ganho ${fmt(ex.money, 0)}`;
  el.innerHTML = `
    <span class="xr-ccy" style="--cc:var(--c-${ex.ccy})"><i></i>${ex.ccy}</span>
    <span class="xr-dir ${compra ? "up" : "dn"}">${compra ? EXI.sobe : EXI.desce}${compra ? "Comprar" : "Vender"}</span>
    <span class="xr-i">${EXI.alvo}${alvo}</span>
    <span class="xr-i">${EXI.balanca}RR ${ex.rr}:1</span>
    <span class="xr-i">${EXI.lote}${lote}</span>
    <span class="xr-i ${ex.useSl ? "" : "dn"}">${ex.useSl ? EXI.escudo : EXI.escudoOff}${ex.useSl ? "com SL" : "SEM SL"}</span>`;
}

function execMsg(txt, bad = false) {
  const el = $("exec-msg");
  el.innerHTML = txt ? `<span class="${bad ? "stale" : ""}">${txt}</span>` : "";
}

function renderKill() {
  const b = $("kill-btn");
  b.textContent = ex.kill ? "KILL ATIVO" : "KILL";
  b.className = "kill" + (ex.kill ? " on" : "");
  $("btn-plan").disabled = ex.kill;
}

/* rótulo do alvo: manual em pips, ou orçamento do TF (e a fatia dele, se < 100%) */
function alvoTxt(p, curto = true) {
  if (p.tp_mode === "manual") return `alvo${curto ? "" : " manual"} ${fmt(p.tp_pips_manual, 0)}p`;
  const pct = p.tp_pct == null ? 100 : Number(p.tp_pct);
  return `${curto ? "orç." : "orçamento"} ${p.tf}` + (pct < 100 ? ` · ${fmt(pct, 0)}%` : "");
}

function renderPlan(res, blocked = "") {
  const el = $("exec-plan");
  const p = res && res.plan;
  if (!p) { el.innerHTML = ""; return; }
  ex.plan = blocked ? null : p;
  const noSl = p.use_sl === false;                     // EA antigo não manda o campo
  const legs = p.legs.map((l) => `
    <div class="pos">
      <span><span class="sym">${l.sym}</span> <span class="side-${l.side}">${l.side === "buy" ? "▲ BUY" : "▼ SELL"}</span> ${fmt(l.lot, 2)}</span>
      <span class="sub2">TP ${fmt(l.tp_pips, 0)}p${l.budget_pips > l.tp_pips ? ` de ${fmt(l.budget_pips, 0)}p` : ""} · ${noSl ? "SEM SL" : `SL ${fmt(l.sl_pips, 0)}p`}</span>
      <span class="pnl2">${l.tp_money != null ? `<span class="up">+${fmt(l.tp_money, 2)}</span>` : ""}<span class="dn">-${fmt(l.risk_money, 2)}</span></span>
      <span class="sub">@ ${l.price} · ${noSl ? "sem SL" : `SL ${l.sl}`} · TP ${l.tp}</span>
    </div>`).join("");
  const skipped = (p.skipped || []).map((s) => `<span class="stale">${s.sym}: ${s.reason}</span>`).join(" · ");
  const alvo = alvoTxt(p);
  // ganho da cesta se o alvo bater (EA antigo não manda target_total)
  const ganho = p.target_total == null ? ""
    : `ganho <b class="up">+${fmt(p.target_total, 2)}</b> · `;
  el.innerHTML = `
    <div class="plan-head">
      <span><b>${p.ccy}</b> <span class="side-${p.dir}">${p.dir === "sell" ? "▼ VENDER" : "▲ COMPRAR"}</span>
        · RR ${fmt(p.rr, 1)}:1 · ${alvo}${noSl ? ' <span class="badge-nosl">SEM SL</span>' : ""}</span>
      <span>${ganho}risco${noSl ? " ref." : ""} <b class="dn">${fmt(p.risk_total, 2)}</b> (${fmt(p.risk_pct, 2)}%)</span>
    </div>
    ${p.target_capped ? `<div class="meta stale">ganho alvo reduzido para
      ${fmt(p.target_money, 2)}: o pedido implicava risco (alvo/RR) acima do teto
      da conta.</div>` : ""}
    ${legs}
    ${noSl ? `<div class="meta stale">SEM STOP LOSS: o lote foi dimensionado por uma
      distância de referência (alvo/RR), mas a perda NÃO tem trava — só fecha na mão
      ou no alvo.</div>` : ""}
    ${skipped ? `<div class="meta">${skipped}</div>` : ""}
    ${blocked ? `<div class="meta stale">${blocked}</div>`
              : `<button id="btn-exec" class="danger">EXECUTAR ${p.legs.length} ORDENS REAIS</button>`}`;
  if (!blocked) $("btn-exec").onclick = confirmExecute;
}

async function doPlan() {
  if (ex.tpMode === "manual" && !(ex.tpPips >= 1 && ex.tpPips <= 20000)) {
    execMsg("alvo manual: informe de 1 a 20000 pips.", true);
    return;
  }
  if (ex.tpMode === "atr" && !(ex.tpPct >= 1 && ex.tpPct <= 100)) {
    execMsg("% do orçamento: informe de 1 a 100.", true);
    return;
  }
  if (ex.sizeMode === "money" && !(ex.money >= 1 && ex.money <= 1000000)) {
    execMsg("ganho alvo: informe de 1 a 1000000.", true);
    return;
  }
  // o risco deixou de ser uma pastilha fixa e virou campo livre (slider ou
  // digitado): agora ele também precisa ser conferido antes de sair daqui
  if (ex.sizeMode === "risk" && !(ex.risk > 0 && ex.risk <= ex.maxRisk)) {
    execMsg(`risco: informe de 0,05 a ${fmt(ex.maxRisk, 2)}%.`, true);
    return;
  }
  execMsg("montando cesta (dry-run)…");
  $("exec-plan").innerHTML = "";
  const res = await api("/api/exec/plan", {
    ccy: ex.ccy, dir: ex.dir, rr: ex.rr, risk_pct: ex.risk, tf: ex.tf,
    sl: ex.useSl, tp_mode: ex.tpMode, tp_pips: ex.tpPips, tp_pct: ex.tpPct,
    size_mode: ex.sizeMode, target_money: ex.money,
  });
  if (!res.ok) { execMsg(`plano falhou: ${res.error || res.stage}`, true); return; }
  // EA antigo ignora sl/tp_mode/tp_pct/size_mode e devolve SL + orçamento inteiro
  // dimensionado pelo risco%, sem avisar — daria uma cesta com outro tamanho
  const p = res.plan || {};
  const ignorou = (!ex.useSl && p.use_sl !== false) ||
                  (ex.tpMode === "manual" && p.tp_mode !== "manual") ||
                  (ex.tpMode === "atr" && ex.tpPct !== 100 && Number(p.tp_pct) !== ex.tpPct) ||
                  (ex.sizeMode === "money" && p.size_mode !== "money");
  if (ignorou) {
    execMsg("o EA ignorou o alvo manual / a % do orçamento / o ganho em $ / o modo sem SL — "
      + "recompile e re-anexe o OrderBridge (v1.12+). O plano abaixo é o antigo e NÃO pode ser executado.", true);
    renderPlan(res, "plano fora do que foi pedido — execução bloqueada até atualizar o EA.");
    return;
  }
  execMsg(`plano pronto — dry-run, NADA foi enviado. Posições abertas em ${ex.ccy}: ${res.plan.open_pairs_ccy}`);
  renderPlan(res);
}

async function confirmExecute() {
  const p = ex.plan;
  if (!p) return;
  const noSl = p.use_sl === false;
  const alvo = alvoTxt(p, false);
  const txt = `EXECUTAR DE VERDADE?\n\n${p.dir === "sell" ? "VENDER" : "COMPRAR"} cesta ${p.ccy}` +
    `\n${p.legs.length} ordens a mercado` +
    (p.target_total == null ? "" : `\nganho no alvo ${fmt(p.target_total, 2)}`) +
    `\nrisco${noSl ? " de referência" : " total"} ${fmt(p.risk_total, 2)} (${fmt(p.risk_pct, 2)}% da conta)` +
    `\nRR ${fmt(p.rr, 1)}:1 · ${alvo}` +
    (noSl ? "\n\n*** SEM STOP LOSS ***" : "\nstop loss em alvo/RR");
  if (!window.confirm(txt)) { execMsg("execução cancelada."); return; }
  if (noSl && !window.confirm(
    `Confirma ${p.legs.length} ordens SEM STOP LOSS?\n\n` +
    "Nenhuma perda fica travada: só fecha no alvo, na mão ou por margin call.")) {
    execMsg("execução cancelada."); return;
  }
  execMsg("enviando ordens…");
  const res = await api("/api/exec/execute", { plan_id: p.plan_id, ccy: p.ccy });
  if (!res.ok) { execMsg(`execução falhou: ${res.error || res.stage}`, true); return; }
  ex.plan = null;
  $("exec-plan").innerHTML = "";
  execMsg(`executado: ${res.filled}/${res.total} ordens preenchidas.`);
}

async function doClose() {
  if (!window.confirm(`Fechar TODAS as posições do app na cesta ${ex.ccy}?`)) return;
  execMsg("fechando cesta…");
  const res = await api("/api/exec/close", { ccy: ex.ccy });
  if (res.ok) execMsg(`fechadas ${res.closed} posições de ${ex.ccy}.`);
  else execMsg(`fechar falhou: ${res.error || res.stage}${res.closed != null ? ` (fechou ${res.closed}, falhou ${res.failed})` : ""}`, true);
}

async function toggleKill() {
  const to = !ex.kill;
  if (to && !window.confirm("Ativar KILL SWITCH? Todo comando de ordem será recusado até desativar.")) return;
  if (!to && !window.confirm("Desativar o kill switch e voltar a aceitar comandos?")) return;
  const res = await api("/api/exec/kill", { engaged: to });
  ex.kill = res.kill;
  renderKill();
}

async function initExec() {
  renderExecPickers();
  $("btn-plan").onclick = doPlan;
  $("btn-close").onclick = doClose;
  $("kill-btn").onclick = toggleKill;
  try {
    const st = await api("/api/exec/status");
    ex.kill = st.kill; ex.enabled = st.exec_enabled;
    if (st.max_risk_pct > 0) {
      ex.maxRisk = st.max_risk_pct;
      ex.risk = clampN(ex.risk, 0.05, ex.maxRisk);
      renderExecPickers();      // a faixa do slider de risco mudou
    }
    renderKill();
    if (!st.exec_enabled) execMsg("modo dry-run: execução real desligada (EXEC_ENABLED=0).");
  } catch (e) { /* backend antigo */ }
}

/* ---------- registro das páginas ----------
   O diffing por painel que morava no render() raiz vem pra cá, partido em
   dois: cada aba calcula só o sig do que ela mostra. Cada painel continua
   sendo redesenhado apenas quando O DADO DELE muda — o WS chega ~1x/s (tick
   do equity) mas não refazemos o gráfico de 500 barras nem a tabela de
   métricas à toa. O sig do CSS é por CONTEÚDO (barra fechada + controles),
   não pelo ts do export (que muda a cada 2s sem a plotagem mudar). */
let rendered = {};
const last1 = (a) => (a && a.length ? a[a.length - 1] : 0);
const rvals = (o) => (o ? Object.keys(o).map((k) => Math.round((o[k] || 0) * 100) / 100) : null);

/* ícones da barra de abas: SVG inline, traço em currentColor (segue o tema) */

PAGES.trade = {
  label: "Trade",
  icon: svgIcon(`<path d="M3 17l5-6 4 3 5-8 4 4"/><path d="M3 21h18"/>`),

  mount() { initExec(); },

  reset() {
    rendered = {};
    ex.plan = null;
    if ($("exec-plan")) $("exec-plan").innerHTML = "";
    initExec();                        // status de execução da conta nova
  },

  update(payload) {
    const acc = payload.account || {}, day = payload.day || {};
    const sig = {
      acc: JSON.stringify([acc.connected, acc.account,
        (acc.positions || []).map((p) => [p.ticket, p.price_current, p.profit, p.sl, p.tp])]),
      day: JSON.stringify([day.date, day.closed_total, day.baskets_open, day.baskets_closed,
        (day.equity_curve || []).length, last1(day.equity_curve)]),
    };
    if (sig.acc !== rendered.acc) { renderAccount(acc); rendered.acc = sig.acc; }
    if (sig.day !== rendered.day) { renderDay(day); rendered.day = sig.day; }
  },
};

PAGES.analise = {
  label: "Análise",
  icon: svgIcon(`<path d="M4 20V9M9 20V4M14 20v-8M19 20v-5"/>`),

  mount() { initCssControls(); },

  reset() { rendered = {}; },

  update(payload) {
    const s = (payload.state && payload.state.sources) || {};
    const cd = s.css && s.css.data;
    const cb = cd && cd.tfs && (cd.tfs.find((t) => t.tf === cssTf) || cd.tfs[0]);
    const ad = s.atr && s.atr.data;
    const sig = {
      // cssInlineW: largura do card entra no sig pra o gráfico ser redesenhado
      // quando a janela do desktop muda de tamanho (troca de 1 pra 2 colunas)
      css: JSON.stringify([cssTf, cssShiftPx, cssPxPerBar, s.css && s.css.stale, cssInlineW(),
        rvals(cb && cb.vals), cb && cb.hist && last1(cb.hist.t), cd && cd.box, cd && cd.scale_max,
        cssFs, cssFsRotate, cssFs ? window.innerWidth + "x" + window.innerHeight : 0,
        cssFs ? [...cssFsHidden].join(",") : "", cssCursorOn, cssReplayTime,
        cssFs ? cssFsPanelMin : 0]),
      ifm: JSON.stringify([s.ifm && s.ifm.data && s.ifm.data.ts, ifmTf, metTf]),
      // conteúdo VISÍVEL do ATR (só redesenha quando muda uma célula, não a cada export)
      atr: JSON.stringify([s.atr && s.atr.stale, ad && ad.tf, (ad && ad.rows || []).map((r) =>
        r.ok ? `${r.sym}:${(r.orc || 0).toFixed(2)}:${(r.andou || 0).toFixed(2)}:${(r.saldo || 0).toFixed(2)}:${(r.net || 0).toFixed(2)}:${Math.round(r.pips || 0)}:${r.status}` : `${r.sym}:nd`)]),
    };
    if (sig.css !== rendered.css) { renderCSS(s.css); rendered.css = sig.css; }
    if (sig.ifm !== rendered.ifm) { renderIFM(s.ifm); rendered.ifm = sig.ifm; }
    if (sig.atr !== rendered.atr) { renderATR(s.atr); rendered.atr = sig.atr; }
  },
};
