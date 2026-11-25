/* FM App — núcleo do shell (core)
   Token/gate, WebSocket, helpers compartilhados, tema, contas, topbar ao vivo,
   busca rápida (⌘K) e roteador de abas. Ordem no index.html: core.js primeiro. */
"use strict";

const $ = (id) => document.getElementById(id);
const CCY_ORDER = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"];
window.CCY_ORDER = CCY_ORDER;

const CCY_GROUPS = [
  { id: "toquio", name: "Tóquio", ccys: ["JPY", "AUD", "NZD"] },
  { id: "londres", name: "Londres", ccys: ["EUR", "GBP", "CHF"] },
  { id: "ny", name: "Nova York", ccys: ["USD", "CAD"] },
];
window.CCY_GROUPS = CCY_GROUPS;

const CCY_COLORS = Object.fromEntries(
  ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"].map((c) => [c, `var(--c-${c})`]));

let token = localStorage.getItem("app_token") || "";
let ws = null;
let retryMs = 1000;
let last = null;
let accId = localStorage.getItem("acc_id") || "";
let accounts = [];

/* ---------- tema ---------- */
const THEME_SVGS = {
  dark: `<svg class="th-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>`,
  light: `<svg class="th-ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>`,
  auto: `<svg class="th-ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 3v18a9 9 0 0 0 0-18z" fill="currentColor" stroke="none"/></svg>`,
};
window.THEME_SVGS = THEME_SVGS;

const THEME_DATA = [
  { id: "dark", icon: THEME_SVGS.dark, name: "Escuro", full: "Escuro", desc: "Modo escuro padrão", bg: "#0b0c0b", acc: "#d9ff52" },
  { id: "light", icon: THEME_SVGS.light, name: "Claro", full: "Claro", desc: "Modo claro", bg: "#f3f4f6", acc: "#111827" },
  { id: "auto", icon: THEME_SVGS.auto, name: "Automático", full: "Automático (sistema)", desc: "Segue o sistema", bg: "#0b0c0b", acc: "#d9ff52" },
];
window.THEME_DATA = THEME_DATA;

const THEMES = THEME_DATA.map((t) => t.id);
window.THEMES = THEMES;

const THEME_UI = Object.fromEntries(THEME_DATA.map((t) => [t.id, [t.icon, t.full, t.bg, t.acc]]));
window.THEME_UI = THEME_UI;

const sysLight = window.matchMedia("(prefers-color-scheme: light)");
let theme = localStorage.getItem("fm_theme") || "dark";
if (!THEMES.includes(theme)) theme = "dark";
window.getTheme = () => theme;

function applyTheme() {
  const eff = theme === "auto" ? (sysLight.matches ? "light" : "dark") : theme;
  document.documentElement.dataset.theme = eff;
  const bg = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  if (bg && $("meta-theme")) $("meta-theme").setAttribute("content", bg);
  const info = THEME_UI[theme] || THEME_UI.dark;
  const [icon, label] = info;
  for (const id of ["theme-btn", "mob-theme-btn"]) {
    const b = $(id);
    if (b) {
      b.innerHTML = icon;
      b.title = `Tema: ${label} — toque p/ alternar`;
    }
  }
  if (window.updateThemeUIs) window.updateThemeUIs();
}
window.applyTheme = applyTheme;

function setTheme(t) {
  if (!THEMES.includes(t)) t = "dark";
  const changed = (theme !== t);
  theme = t;
  localStorage.setItem("fm_theme", theme);
  applyTheme();
  if (changed) {
    for (const p of Object.values(PAGES)) {
      if (p && p.reset && p.live !== false) p.reset();
    }
    if (typeof render === "function" && last) render(last);
    if (activePage === "config" && typeof cfRender === "function") cfRender();
  }
}
window.setTheme = setTheme;

function cycleTheme() {
  const next = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
  setTheme(next);
}
window.cycleTheme = cycleTheme;

function initTheme() {
  for (const id of ["theme-btn", "mob-theme-btn"]) {
    const tb = $(id);
    if (tb) tb.addEventListener("click", cycleTheme);
  }
  sysLight.addEventListener("change", () => { if (theme === "auto") applyTheme(); });
  applyTheme();
}

/* ---------- gate ---------- */
async function tryToken(t) {
  try {
    const r = await fetch(`/api/ping?token=${encodeURIComponent(t)}`);
    return r.ok;
  } catch (e) {
    return null;
  }
}

function showGate(msg = "") {
  $("gate").classList.add("show");
  $("gate-err").textContent = msg;
  $("tabbar").hidden = true;
  $("cfg-btn").hidden = true;
  if ($("mob-cfg-btn")) $("mob-cfg-btn").hidden = true;
}

$("gate-go").addEventListener("click", async () => {
  const t = $("gate-token").value.trim();
  if (!t) return;
  $("gate-err").textContent = "Verificando…";
  $("gate-go").disabled = true;
  const ok = await tryToken(t);
  $("gate-go").disabled = false;
  if (ok === null) {
    $("gate-err").textContent = "Erro de rede — verifique se o backend está acessível.";
  } else if (ok) {
    token = t;
    localStorage.setItem("app_token", t);
    $("gate").classList.remove("show");
    await start();
  } else {
    $("gate-err").textContent = "Token recusado.";
  }
});
$("gate-token").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("gate-go").click();
});

/* ---------- websocket ---------- */
function setConn(clsName, txt) {
  const el = $("conn");
  if (el) el.className = "conn pill-stat " + clsName;
  if ($("conn-txt")) $("conn-txt").textContent = txt;
  const mel = $("mob-conn");
  if (mel) mel.className = "conn " + clsName;
  if ($("mob-conn-txt")) $("mob-conn-txt").textContent = txt;
}

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const acc = accId ? `&account=${encodeURIComponent(accId)}` : "";
  ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(token)}${acc}`);
  setConn("", "conectando…");

  ws.onopen = () => {
    retryMs = 1000;
    setConn("ok", "ao vivo");
    if ($("acc-sub") && ($("acc-sub").textContent === "Terminal MT5" || $("acc-sub").textContent === "Conectando…")) {
      $("acc-sub").textContent = "Conectado";
    }
  };
  ws.onmessage = (ev) => {
    last = JSON.parse(ev.data);
    scheduleRender();
  };
  ws.onclose = (ev) => {
    if (ev.code === 4401) { showGate("Sessão expirada — cole o token de novo."); return; }
    setConn("err", retryMs > 3000 ? "offline · tentando…" : "reconectando…");
    setTimeout(connect, retryMs);
    retryMs = Math.min(retryMs * 1.7, 15000);
  };
  ws.onerror = () => ws.close();
}

/* ---------- helpers ---------- */
const fmt = (v, d = 2) => (v == null ? "—" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d }));
const signed = (v, d = 2) => (v > 0 ? "+" : "") + fmt(v, d);
const cls = (v) => (v > 0 ? "up" : v < 0 ? "dn" : "");
const clsPnl = (v) => (v > 0 ? "up" : v < 0 ? "loss" : "");

const CUIABA_OFF = -4 * 3600;
const SRV_SHIFT_PADRAO = 7 * 3600;
const SRV_SHIFT_MIN = -6 * 3600, SRV_SHIFT_MAX = 14 * 3600;
const shiftOk = (v) => v != null && isFinite(v) && v >= SRV_SHIFT_MIN && v <= SRV_SHIFT_MAX;
const srvShiftSalvo = Number(localStorage.getItem("fm_srv_shift"));
let srvShift = shiftOk(srvShiftSalvo) ? srvShiftSalvo : SRV_SHIFT_PADRAO;
const p2 = (v) => String(v).padStart(2, "0");
const dSrv = (ts) => new Date((ts - srvShift) * 1000);
const dOp = (ts) => new Date(ts * 1000);
const dReal = (ts) => new Date((ts + CUIABA_OFF) * 1000);
const hmSrv = (ts) => `${p2(dSrv(ts).getUTCHours())}:${p2(dSrv(ts).getUTCMinutes())}`;
const hmReal = (ts) => `${p2(dReal(ts).getUTCHours())}:${p2(dReal(ts).getUTCMinutes())}`;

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

/* ---------- API ---------- */
async function api(path, body) {
  const acc = accId ? `&account=${encodeURIComponent(accId)}` : "";
  const sep = path.includes("?") ? "&" : "?";
  const r = await fetch(`${path}${sep}token=${encodeURIComponent(token)}${acc}`, body ? {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ account: accId, ...body }),
  } : undefined);
  return r.json();
}

/* ---------- seletor de conta (multi-conta) ---------- */
function updateAccountBadge(label) {
  const av = $("acc-avatar");
  if (av) {
    const clean = String(label || "FM").replace(/[^A-Za-z0-9À-ÿ\s]/g, " ").trim();
    const parts = clean.split(/\s+/).filter(Boolean);
    const ini = parts.length >= 2 ? (parts[0][0] + parts[1][0]) : (clean || "FM").slice(0, 2);
    av.textContent = ini.toUpperCase();
  }
  const single = $("acc-single");
  if (single) single.textContent = label || "Conta MT5";
}

async function initAccounts() {
  try {
    accounts = (await api("/api/accounts")).accounts || [];
  } catch (e) { accounts = []; }
  const sel = $("acc-select");
  const single = $("acc-single");
  if (accounts.length <= 1) {
    sel.hidden = true;
    if (single) single.hidden = false;
    accId = accounts[0] ? accounts[0].id : "";
    updateAccountBadge(accounts[0] ? accounts[0].label : "Conta MT5");
    return;
  }
  if (!accounts.some((a) => a.id === accId)) accId = accounts[0].id;
  localStorage.setItem("acc_id", accId);
  sel.innerHTML = "";
  for (const a of accounts) {
    const o = document.createElement("option");
    o.value = a.id; o.textContent = a.label; if (a.id === accId) o.selected = true;
    sel.appendChild(o);
  }
  sel.hidden = false;
  if (single) single.hidden = true;
  const cur = accounts.find((a) => a.id === accId);
  updateAccountBadge(cur ? cur.label : "Conta");
  sel.onchange = () => switchAccount(sel.value);
}

function switchAccount(id) {
  if (id === accId) return;
  accId = id;
  localStorage.setItem("acc_id", id);
  last = null;
  const cur = accounts.find((a) => a.id === accId);
  updateAccountBadge(cur ? cur.label : "Conta");
  for (const p of Object.values(PAGES)) if (p.reset) p.reset();
  const atual = PAGES[activePage];
  if (atual && atual.enter) atual.enter();
  if (ws) { ws.onclose = null; try { ws.close(); } catch (e) {} }
  connect();
}

/* ---------- topbar ao vivo & alertas ---------- */
function updateTopbar(payload) {
  const acc = payload.account || {};
  const day = payload.day || {};
  const st = (payload.state && payload.state.sources) || {};
  const a = acc.account;

  if (acc.connected && a) {
    if ($("tb-equity-val")) $("tb-equity-val").textContent = fmt(a.equity);
    const op = $("tb-open-val");
    if (op) {
      op.textContent = signed(a.profit);
      op.className = "pl-val " + cls(a.profit);
    }
    if ($("tb-pos-val")) $("tb-pos-val").textContent = String((acc.positions || []).length);
    if ($("acc-sub")) $("acc-sub").textContent = `${a.login} · ${a.server}`;
  } else {
    if ($("tb-equity-val")) $("tb-equity-val").textContent = "—";
    if ($("tb-open-val")) { $("tb-open-val").textContent = "—"; $("tb-open-val").className = "pl-val"; }
    if ($("tb-pos-val")) $("tb-pos-val").textContent = "0";
    if ($("acc-sub")) $("acc-sub").textContent = "MT5 offline";
  }

  const dv = $("tb-day-val");
  if (dv) {
    const net = day.net_total != null ? day.net_total : day.closed_total;
    dv.textContent = net == null ? "—" : signed(net);
    dv.className = "pl-val " + cls(net);
  }

  const prop = payload.prop;
  const tbProp = $("tb-prop");
  if (tbProp) {
    if (prop && prop.targets) {
      tbProp.hidden = false;
      const t = prop.targets, to = prop.totals || {};
      const parts = [];
      if (t.dd_room_today != null) parts.push(`Dia ${fmt(t.dd_room_today, 0)}`);
      if (t.dd_room_total != null) parts.push(`Shield ${fmt(t.dd_room_total, 0)}`);
      if (to.need_days) parts.push(`${to.valid_days || 0}/${to.need_days}d`);
      const shortLab = (prop.firm && prop.label && prop.label.toLowerCase().startsWith(prop.firm.toLowerCase() + " "))
        ? prop.label.slice(prop.firm.length + 1)
        : (prop.label || "Mesa");
      tbProp.title = `${prop.label || "Mesa"} — clique para abrir Metas`;
      if ($("tb-prop-lab")) $("tb-prop-lab").textContent = `${shortLab}:`;
      if ($("tb-prop-val")) {
        $("tb-prop-val").textContent = parts.join(" · ") || "ativo";
        $("tb-prop-val").className = "pl-val " + (prop.status === "violado" ? "dn" : prop.status === "atencao" ? "warn" : prop.status === "liberado" ? "up" : "");
      }
    } else {
      tbProp.hidden = true;
    }
  }

  if ($("ph-clock")) {
    const agora = new Date();
    const dStr = agora.toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "short" });
    const hStr = agora.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    $("ph-clock").textContent = `${dStr} · ${hStr}`;
  }

  // Alertas para o sino
  const alerts = [];
  if (!acc.connected) alerts.push({ tone: "dn", title: "MT5 desconectado", msg: "Sem leitura de conta/posições." });
  if (prop && prop.targets) {
    const t = prop.targets, to = prop.totals || {};
    if (t.dd_room_today != null && t.daily_limit && t.dd_room_today <= t.daily_limit * 0.25) {
      alerts.push({ tone: t.dd_room_today <= 0 ? "dn" : "warn", title: "Limite diário da mesa", msg: `Folga restante hoje: ${fmt(t.dd_room_today)} (de ${fmt(t.daily_limit)}).` });
    }
    if (t.dd_room_total != null && t.total_limit && t.dd_room_total <= t.total_limit * 0.25) {
      alerts.push({ tone: t.dd_room_total <= 0 ? "dn" : "warn", title: "Risk Shield próximo do piso", msg: `Folga total: ${fmt(t.dd_room_total)} (piso ${fmt(to.dd_floor)}).` });
    }
    if (to.worst_open && t.max_trade_loss && to.worst_open.profit <= -t.max_trade_loss * 0.7) {
      alerts.push({ tone: to.worst_open.profit <= -t.max_trade_loss ? "dn" : "warn", title: `Trade ${to.worst_open.symbol} perto de -2%`, msg: `Flutuante ${signed(to.worst_open.profit)} vs teto -${fmt(t.max_trade_loss)}.` });
    }
  }
  for (const [k, lab] of [["css", "CSS"], ["ifm", "IFM"], ["atr", "ATR"]]) {
    const s = st[k];
    if (!s || !s.ok) alerts.push({ tone: "warn", title: `${lab} sem dados`, msg: "Aguardando arquivo do indicador." });
    else if (s.stale) alerts.push({ tone: "warn", title: `${lab} desatualizado`, msg: `Último export há ${Math.round(s.age_s || 0)}s.` });
  }
  if (typeof ex !== "undefined" && ex.kill) {
    alerts.push({ tone: "dn", title: "KILL SWITCH LIGADO", msg: "Ordens bloqueadas até desativar." });
  }
  const atrRows = (st.atr && st.atr.data && st.atr.data.rows) || [];
  const esgot = atrRows.filter((r) => r.ok && r.status === "ESGOT").length;
  if (esgot > 0) alerts.push({ tone: "warn", title: `${esgot} par(es) com ATR esgotado`, msg: "Orçamento do dia atingido na tabela ATR." });

  const badge = $("bell-badge"), dot = $("mob-bell-dot"), cnt = $("bell-count"), list = $("bell-list");
  if (badge) { badge.textContent = String(alerts.length); badge.hidden = alerts.length === 0; }
  if (dot) dot.hidden = alerts.length === 0;
  if (cnt) cnt.textContent = `${alerts.length} ativo(s)`;
  if (list) {
    list.innerHTML = alerts.length
      ? alerts.map((al) => `<div class="bell-item ${al.tone}"><b>${al.title}</b><span>${al.msg}</span></div>`).join("")
      : `<div class="empty">Nenhum alerta ativo. Tudo operando normalmente.</div>`;
  }
}

/* ---------- roteador de abas ---------- */
const svgIcon = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
const PAGES = {};
let activePage = "";
let mounted = false;

const PAGE_TITLES = {
  trade: ["Painel de Operações", "Conta, posições abertas, desempenho da semana e execução de cesta"],
  analise: ["Análise de Força", "Curva CSS em tempo real, replay histórico e orçamento ATR"],
  reports: ["Reports & Estatísticas", "Resultados líquidos, curva de saldo e consistência"],
  metas: ["Metas & Desafios", "Regras de mesa, drawdown, projeção e calendário"],
  diario: ["Diário de Operações", "Notas por dia, disciplina e cruzamento por etiqueta"],
  config: ["Configurações & Diagnóstico", "Saúde dos terminais MT5, temas e cache do PWA"],
};

const pageNames = () => Object.keys(PAGES);

function pageFromHash() {
  const h = (location.hash || "").replace(/^#\/?/, "");
  if (PAGES[h]) return h;
  const saved = localStorage.getItem("fm_page");
  if (PAGES[saved]) return saved;
  return pageNames().find((n) => PAGES[n].tab !== false) || pageNames()[0];
}

function buildTabs() {
  const bar = $("tabbar");
  bar.innerHTML = "";
  for (const name of pageNames()) {
    const p = PAGES[name];
    if (p.tab === false) continue;
    const b = document.createElement("button");
    b.dataset.page = name;
    b.type = "button";
    b.title = p.label || name;
    b.innerHTML = `${p.icon || ""}<span>${p.label || name}</span>`;
    b.onclick = () => goTo(name);
    bar.appendChild(b);
  }
}

function goTo(name) {
  if (!PAGES[name] || name === activePage) return;
  const prev = PAGES[activePage];
  if (prev && prev.leave) prev.leave();

  activePage = name;
  localStorage.setItem("fm_page", name);
  document.querySelectorAll("main > .page").forEach((el) => {
    el.hidden = el.dataset.page !== name;
  });
  $("tabbar").querySelectorAll("button").forEach((b) => {
    b.classList.toggle("on", b.dataset.page === name);
  });
  const isCfg = !!(PAGES[name] && PAGES[name].tab === false);
  if ($("cfg-btn")) $("cfg-btn").classList.toggle("on", isCfg);
  if ($("mob-cfg-btn")) $("mob-cfg-btn").classList.toggle("on", isCfg);
  if (location.hash !== `#/${name}`) location.hash = `#/${name}`;

  const [ttl, sub] = PAGE_TITLES[name] || [PAGES[name].label || name, ""];
  if ($("page-title")) $("page-title").textContent = ttl;
  if ($("page-sub")) $("page-sub").textContent = sub;
  document.title = `${ttl} · FM App`;

  const p = PAGES[name];
  if (p.enter) p.enter();
  if (last) render(last);
}

function initRouter() {
  buildTabs();
  window.addEventListener("hashchange", () => goTo(pageFromHash()));
  const first = pageFromHash();
  activePage = "";
  goTo(first);
}

/* ---------- busca rápida (⌘K) e sino ---------- */
function initShellUi() {
  const brand = document.querySelector(".brand-wrap");
  if (brand) brand.onclick = () => goTo("trade");
  if ($("mob-cfg-btn")) $("mob-cfg-btn").onclick = () => goTo("config");

  const toggleBell = (e) => {
    e.stopPropagation();
    const pop = $("bell-pop");
    if (pop) pop.hidden = !pop.hidden;
  };
  if ($("bell-btn")) $("bell-btn").onclick = toggleBell;
  if ($("mob-bell-btn")) $("mob-bell-btn").onclick = toggleBell;
  document.addEventListener("click", (e) => {
    const wrap = $("bell-wrap"), pop = $("bell-pop");
    if (pop && !pop.hidden && wrap && !wrap.contains(e.target) && e.target !== $("mob-bell-btn")) {
      pop.hidden = true;
    }
  });

  const modal = $("cmd-modal"), inp = $("cmd-input"), res = $("cmd-results");
  let cmdList = [], cmdSel = 0;
  const openCmd = () => {
    if (!modal) return;
    modal.hidden = false;
    inp.value = "";
    cmdSel = 0;
    renderCmd("");
    setTimeout(() => inp.focus(), 20);
  };
  const closeCmd = () => { if (modal) modal.hidden = true; };

  const CMD_PAIRS = [
    "EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "USDJPY",
    "EURGBP", "EURAUD", "EURNZD", "EURCAD", "EURCHF", "EURJPY",
    "GBPAUD", "GBPNZD", "GBPCAD", "GBPCHF", "GBPJPY",
    "AUDNZD", "AUDCAD", "AUDCHF", "AUDJPY",
    "NZDCAD", "NZDCHF", "NZDJPY",
    "CADCHF", "CADJPY", "CHFJPY",
  ];

  function paintCmdSel() {
    if (!res) return;
    res.querySelectorAll(".cmd-item").forEach((el, idx) => {
      el.classList.toggle("on", idx === cmdSel);
      if (idx === cmdSel) el.scrollIntoView({ block: "nearest" });
    });
  }

  const normTxt = (v) => String(v || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  function renderCmd(q) {
    if (!res) return;
    const s = normTxt(q.trim());
    const items = [];
    for (const [id, p] of Object.entries(PAGES)) {
      const [ttl] = PAGE_TITLES[id] || [p.label || id];
      items.push({ label: ttl, hint: p.label || id, tag: "aba", run: () => goTo(id) });
    }
    for (const c of CCY_ORDER) {
      items.push({
        label: `Cesta ${c}`, hint: "selecionar moeda na execução", tag: "moeda",
        run: () => {
          goTo("trade");
          if (typeof ex !== "undefined" && typeof renderExecPickers === "function") {
            ex.ccy = c; ex.pairs = null; renderExecPickers();
            const card = $("card-exec"); if (card) card.scrollIntoView({ behavior: "smooth" });
          }
        },
      });
    }
    for (const pair of CMD_PAIRS) {
      items.push({
        label: pair, hint: `isolar par ${pair} na execução`, tag: "par",
        run: () => {
          goTo("trade");
          if (typeof ex !== "undefined" && typeof renderExecPickers === "function") {
            ex.ccy = pair.slice(0, 3);
            ex.pairs = new Set([pair]);
            renderExecPickers();
            const card = $("card-exec"); if (card) card.scrollIntoView({ behavior: "smooth" });
          }
        },
      });
    }
    items.push({ label: "Alternar tema (Escuro / Claro / Auto)", hint: "aparência", tag: "ação", run: () => cycleTheme() });
    items.push({ label: "Montar cesta (dry-run)", hint: "simular plano", tag: "ação", run: () => { goTo("trade"); if (typeof doPlan === "function") doPlan(); } });
    items.push({ label: "Tela cheia do gráfico CSS", hint: "análise expandida", tag: "ação", run: () => { goTo("analise"); if (typeof openCssFs === "function") openCssFs(); } });

    cmdList = s
      ? items.filter((i) => normTxt(i.label).includes(s) || normTxt(i.hint).includes(s) || normTxt(i.tag).includes(s))
      : items.slice(0, 14);
    cmdSel = 0;

    res.innerHTML = cmdList.length
      ? cmdList.map((it, idx) => `<button type="button" class="cmd-item${idx === 0 ? " on" : ""}" data-idx="${idx}">
          <span class="cmd-main"><b>${it.label}</b><em>${it.hint}</em></span>
          <span class="cmd-tag">${it.tag}</span>
        </button>`).join("")
      : `<div class="empty">Nenhum resultado para "${q.replace(/</g, "&lt;")}".</div>`;
    res.querySelectorAll(".cmd-item").forEach((b) => {
      b.onclick = () => { cmdList[+b.dataset.idx].run(); closeCmd(); };
    });
  }

  if ($("cmd-btn")) $("cmd-btn").onclick = openCmd;
  if ($("cmd-close")) $("cmd-close").onclick = closeCmd;
  if (modal) modal.onclick = (e) => { if (e.target === modal) closeCmd(); };
  if (inp) {
    inp.oninput = () => renderCmd(inp.value);
    inp.onkeydown = (e) => {
      if (!cmdList.length) return;
      if (e.key === "ArrowDown") { e.preventDefault(); cmdSel = (cmdSel + 1) % cmdList.length; paintCmdSel(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); cmdSel = (cmdSel - 1 + cmdList.length) % cmdList.length; paintCmdSel(); }
      else if (e.key === "Enter") { e.preventDefault(); cmdList[cmdSel].run(); closeCmd(); }
    };
  }
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (modal && modal.hidden) openCmd(); else closeCmd();
    } else if (e.key === "Escape" && modal && !modal.hidden) {
      closeCmd();
    }
  });
}

/* ---------- render raiz ---------- */
function shiftDoEstado(d) {
  if (!d) return null;
  if (d.ts_srv && d.ts_gmt) {
    const off = Math.round((d.ts_srv - d.ts_gmt) / 1800) * 1800;
    return off - CUIABA_OFF;
  }
  if (d.ts && d.ts_local) return d.ts - d.ts_local;
  return null;
}

function syncSrvShift(payload) {
  const s = (payload.state && payload.state.sources) || {};
  for (const k of ["css", "ifm", "atr"]) {
    const v = shiftDoEstado(s[k] && s[k].data);
    if (!shiftOk(v)) continue;
    if (v !== srvShift) localStorage.setItem("fm_srv_shift", String(v));
    srvShift = v;
    return;
  }
}

let renderTimer = null, lastRenderMs = 0;
const RENDER_MIN_MS = 1000;
function scheduleRender() {
  if (renderTimer) return;
  const wait = Math.max(0, RENDER_MIN_MS - (performance.now() - lastRenderMs));
  renderTimer = setTimeout(() => {
    renderTimer = null;
    lastRenderMs = performance.now();
    render(last);
  }, wait);
}

function render(payload) {
  if (!payload) return;
  syncSrvShift(payload);
  updateTopbar(payload);
  const p = PAGES[activePage];
  if (p && p.update) p.update(payload);
}

/* ---------- PWA ---------- */
if ("serviceWorker" in navigator) {
  let recarregando = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (recarregando) return;
    recarregando = true;
    location.reload();
  });
  navigator.serviceWorker.register("sw.js").then((reg) => {
    let ultima = 0;
    const checar = () => {
      if (document.visibilityState !== "visible") return;
      if (Date.now() - ultima < 60000) return;
      ultima = Date.now();
      reg.update().catch(() => {});
    };
    checar();
    document.addEventListener("visibilitychange", checar);
  }).catch(() => {});
}

async function forceAppUpdate() {
  try {
    if ("serviceWorker" in navigator) {
      const regs = await navigator.serviceWorker.getRegistrations();
      for (const reg of regs) await reg.unregister();
    }
    if ("caches" in window) {
      const keys = await caches.keys();
      for (const k of keys) await caches.delete(k);
    }
  } catch (e) {}
  location.reload(true);
}
window.forceAppUpdate = forceAppUpdate;
window.addEventListener("resize", scheduleRender);

async function start() {
  await initAccounts();
  if (!mounted) {
    mounted = true;
    for (const p of Object.values(PAGES)) if (p.mount) p.mount();
  }
  $("tabbar").hidden = false;
  $("cfg-btn").hidden = false;
  if ($("mob-cfg-btn")) $("mob-cfg-btn").hidden = false;
  connect();
}

document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  initShellUi();
  initRouter();
  if (token) {
    const ok = await tryToken(token);
    if (ok === true) await start();
    else if (ok === null) showGate("Servidor inacessível — verifique se o backend está rodando.");
    else showGate("Token recusado ou expirado.");
  } else {
    showGate();
  }
});
