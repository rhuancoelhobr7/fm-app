/* FM App — fase 1 (somente leitura)
   Fluxo: token -> /api/ping -> WebSocket /ws -> render dos 4 paineis.
   Reconexão com backoff; badge de conexão no topo. */
"use strict";

const $ = (id) => document.getElementById(id);
const CCY_ORDER = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"];
/* mesmas cores das linhas no indicador MT5 (identidade visual) */
const CCY_COLORS = {
  USD: "#32e132", EUR: "#1e90ff", GBP: "#ff4a4a", JPY: "#ff4aff",
  CHF: "#c0c0c0", CAD: "#ffa500", AUD: "#ffd700", NZD: "#00e5e5",
};

let token = localStorage.getItem("app_token") || "";
let ws = null;
let retryMs = 1000;
let cssTf = localStorage.getItem("css_tf") || "H4";
let ifmTf = localStorage.getItem("ifm_tf") || "H4";
let metTf = localStorage.getItem("met_tf") || "M30";
let last = null;

/* ---------- gate ---------- */
async function tryToken(t) {
  const r = await fetch(`/api/ping?token=${encodeURIComponent(t)}`);
  return r.ok;
}

function showGate(msg = "") {
  $("gate").classList.add("show");
  $("gate-err").textContent = msg;
}

$("gate-go").addEventListener("click", async () => {
  const t = $("gate-token").value.trim();
  if (!t) return;
  if (await tryToken(t)) {
    token = t;
    localStorage.setItem("app_token", t);
    $("gate").classList.remove("show");
    connect();
  } else {
    $("gate-err").textContent = "Token recusado.";
  }
});

/* ---------- websocket ---------- */
function setConn(cls, txt) {
  const el = $("conn");
  el.className = "conn " + cls;
  $("conn-txt").textContent = txt;
}

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(token)}`);
  setConn("", "conectando…");

  ws.onopen = () => { retryMs = 1000; setConn("ok", "ao vivo"); };
  ws.onmessage = (ev) => {
    last = JSON.parse(ev.data);
    render(last);
  };
  ws.onclose = (ev) => {
    if (ev.code === 4401) { showGate("Sessão expirada — cole o token de novo."); return; }
    setConn("err", "reconectando…");
    setTimeout(connect, retryMs);
    retryMs = Math.min(retryMs * 1.7, 15000);
  };
  ws.onerror = () => ws.close();
}

/* ---------- helpers ---------- */
const fmt = (v, d = 2) => (v == null ? "—" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d }));
const signed = (v, d = 2) => (v > 0 ? "+" : "") + fmt(v, d);
const cls = (v) => (v > 0 ? "up" : v < 0 ? "dn" : "");
const hhmm = (ts) => new Date(ts * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });

function metaLine(src, label) {
  if (!src || !src.ok) return `<span class="stale">${label}: sem dados</span>`;
  const age = src.age_s == null ? "" : ` · ${Math.round(src.age_s)}s atrás`;
  return src.stale
    ? `<span class="stale">${label}: DESATUALIZADO${age}</span>`
    : `${label} ao vivo${age}`;
}

function tfTabs(el, tfs, current, onPick) {
  el.innerHTML = "";
  tfs.forEach((tf) => {
    const b = document.createElement("button");
    b.textContent = tf;
    if (tf === current) b.classList.add("on");
    b.onclick = () => onPick(tf);
    el.appendChild(b);
  });
}

/* ---------- render: conta ---------- */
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
  p.className = cls(a.profit);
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
      <span class="${cls(pos.profit)}">${signed(pos.profit)}</span>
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
  return `
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <polygon points="${x(t0)},${H - P} ${line} ${x(t1)},${H - P}" fill="${col}" opacity=".08"/>
      <polyline points="${line}" fill="none" stroke="${col}" stroke-width="2"/>
      <circle cx="${x(t1)}" cy="${y(lastV)}" r="3" fill="${col}"/>
    </svg>
    <div class="eq-legend">
      <span>${hhmm(t0)} → ${hhmm(t1)}</span>
      <span>min ${fmt(lo)} · max ${fmt(hi)}</span>
      <span class="${cls(lastV - first)}">${fmt(lastV)}</span>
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
      <span class="${cls(b.pnl)}">${signed(b.pnl)}</span>
      <em>${b.pairs}p</em>
    </span>`).join("");
  const parts = [];
  if ((day.baskets_open || []).length) parts.push(`<div class="bk-row"><label>Abertas</label>${chips(day.baskets_open)}</div>`);
  if ((day.baskets_closed || []).length) parts.push(`<div class="bk-row"><label>Fechadas</label>${chips(day.baskets_closed)}</div>`);
  $("baskets").innerHTML = parts.join("") || `<div class="empty">Nenhuma cesta hoje.</div>`;

  const tot = $("day-total");
  tot.textContent = signed(day.closed_total);
  tot.className = cls(day.closed_total);
  $("day-closed").innerHTML = (day.closed || []).length ? day.closed.map((d) => `
    <div class="pos">
      <span><span class="sym">${d.symbol}</span> <span class="side-${d.type}">${d.type === "buy" ? "▲ BUY" : "▼ SELL"}</span> ${fmt(d.volume, 2)}</span>
      <span class="sub2">${hhmm(d.time)}</span>
      <span class="${cls(d.profit)}">${signed(d.profit)}</span>
    </div>`).join("") : `<div class="empty">Nenhum fechamento hoje.</div>`;
}

/* ---------- render: CSS (linhas + gauges) ---------- */
const tlabel = (ts, spanS) => spanS > 3 * 86400
  ? new Date(ts * 1000).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })
  : hhmm(ts);

function cssChart(hist, box, smax) {
  if (!hist || !hist.t || hist.t.length < 2 || !hist.vals) return "";
  const W = 600, H = 150, P = 4;
  const n = hist.t.length;
  const x = (j) => (P + (W - 2 * P) * j / (n - 1)).toFixed(1);
  const y = (v) => (H / 2 - (Math.max(-smax, Math.min(smax, v)) / smax) * (H / 2 - P)).toFixed(1);
  const yB0 = y(box), yB1 = y(-box);
  let lines = "";
  for (const c of CCY_ORDER) {
    const s = hist.vals[c];
    if (!s || s.length !== n) continue;
    const pts = s.map((v, j) => `${x(j)},${y(v)}`).join(" ");
    lines += `<polyline points="${pts}" fill="none" stroke="${CCY_COLORS[c]}" stroke-width="1.6" opacity=".92"/>`;
  }
  const span = hist.t[n - 1] - hist.t[0];
  return `
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <rect x="0" y="${yB0}" width="${W}" height="${(yB1 - yB0).toFixed(1)}" fill="rgba(124,133,152,.13)"/>
      <line x1="0" y1="${yB0}" x2="${W}" y2="${yB0}" stroke="var(--line-2)" stroke-dasharray="3 3"/>
      <line x1="0" y1="${yB1}" x2="${W}" y2="${yB1}" stroke="var(--line-2)" stroke-dasharray="3 3"/>
      <line x1="0" y1="${H / 2}" x2="${W}" y2="${H / 2}" stroke="var(--line-2)"/>
      ${lines}
    </svg>
    <div class="eq-legend">
      <span>${tlabel(hist.t[0], span)} → ${tlabel(hist.t[n - 1], span)}</span>
      <span>${n} barras · box ±${fmt(box, 2)}</span>
    </div>`;
}

function renderCSS(src) {
  $("css-meta").innerHTML = metaLine(src, "CSS");
  const data = src && src.data;
  if (!data) { $("css-rows").innerHTML = `<div class="empty">Aguardando css_state.json…</div>`; return; }

  const tfs = data.tfs.map((t) => t.tf);
  if (!tfs.includes(cssTf)) cssTf = tfs[0];
  tfTabs($("css-tabs"), tfs, cssTf, (tf) => { cssTf = tf; localStorage.setItem("css_tf", tf); render(last); });

  const block = data.tfs.find((t) => t.tf === cssTf);
  const box = data.box || 0.2;
  const smax = data.scale_max || 1.0;
  $("css-chart").innerHTML = cssChart(block.hist, box, smax);
  const rows = CCY_ORDER
    .map((c) => ({ c, v: block.vals[c] ?? 0, d: (block.dir || {})[c] ?? 0 }))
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

/* ---------- render raiz ---------- */
function render(payload) {
  if (!payload) return;
  const s = payload.state && payload.state.sources ? payload.state.sources : {};
  renderAccount(payload.account);
  renderDay(payload.day);
  renderCSS(s.css);
  renderIFM(s.ifm);
  renderATR(s.atr);
}

/* ---------- boot ---------- */
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");

(async () => {
  if (token && (await tryToken(token).catch(() => false))) connect();
  else showGate();
})();
