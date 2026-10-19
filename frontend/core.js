/* FM App — núcleo do shell (core)
   Token/gate, WebSocket, helpers compartilhados, tema, contas e o ROTEADOR
   de abas. Não desenha painel nenhum: quem desenha são as páginas que se
   registram em PAGES (ver live.js). Ordem no index.html: core.js primeiro.
   Fluxo: token -> /api/ping -> WebSocket /ws -> render() da aba ATIVA.
   Reconexão com backoff; badge de conexão no topo. */
"use strict";

const $ = (id) => document.getElementById(id);
const CCY_ORDER = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"];
window.CCY_ORDER = CCY_ORDER;
/* Grupos de moedas por sessão de mercado:
   - Tóquio: JPY, AUD, NZD (Ásia / Pacífico)
   - Londres: EUR, GBP, CHF (Europa)
   - Nova York: USD, CAD (América) */
const CCY_GROUPS = [
  { id: "toquio", name: "Tóquio", ccys: ["JPY", "AUD", "NZD"] },
  { id: "londres", name: "Londres", ccys: ["EUR", "GBP", "CHF"] },
  { id: "ny", name: "Nova York", ccys: ["USD", "CAD"] },
];
window.CCY_GROUPS = CCY_GROUPS;
/* Cores das moedas: os valores moram no styles.css (`--c-USD`…), um jogo por
   tema — no claro os tons neon do escuro somem no branco. Aqui só os tokens:
   var() vale tanto em style inline quanto em atributo de SVG inline, então a
   troca de tema repinta as linhas do gráfico sem re-render. */
const CCY_COLORS = Object.fromEntries(
  ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"].map((c) => [c, `var(--c-${c})`]));

let token = localStorage.getItem("app_token") || "";
let ws = null;
let retryMs = 1000;
let last = null;                                    // último payload do WS
let accId = localStorage.getItem("acc_id") || "";   // conta MT5 selecionada
let accounts = [];

/* ---------- tema ---------- */
/* Temas disponíveis no app e especialmente no modo tela cheia do gráfico CSS:
   - dark: Escuro padrão (grafite)
   - blue: Azul noturno / Midnight Ocean
   - orange: Laranja / Âmbar Sunset
   - emerald: Esmeralda / Matrix
   - purple: Roxo / Ametista Cyberpunk
   - light: Claro (daylight)
   - auto: Segue o sistema (claro no dia, escuro à noite)
*/
const THEME_DATA = [
  { id: "dark", icon: "🌙", name: "Grafite", full: "Escuro (Grafite)", desc: "Neutro profissional", bg: "#070a11", acc: "#7aa8ff" },
  { id: "blue", icon: "🌊", name: "Azul", full: "Azul (Midnight Ocean)", desc: "Oceano profundo", bg: "#091a38", acc: "#38bdf8" },
  { id: "orange", icon: "🔥", name: "Laranja", full: "Laranja (Âmbar Sunset)", desc: "Sunset quente", bg: "#271205", acc: "#f97316" },
  { id: "emerald", icon: "🌲", name: "Esmeralda", full: "Esmeralda (Matrix)", desc: "Floresta profunda", bg: "#062217", acc: "#10b981" },
  { id: "purple", icon: "🔮", name: "Roxo", full: "Roxo (Ametista)", desc: "Cosmic neon", bg: "#1d0933", acc: "#a855f7" },
  { id: "light", icon: "☀️", name: "Claro", full: "Claro (Daylight)", desc: "Alta legibilidade", bg: "#eef2f7", acc: "#2563eb" },
  { id: "auto", icon: "🌗", name: "Automático", full: "Automático (sistema)", desc: "Segue o sistema", bg: "#070a11", acc: "#7aa8ff" },
];
window.THEME_DATA = THEME_DATA;

const THEMES = THEME_DATA.map((t) => t.id);
window.THEMES = THEMES;

const THEME_UI = Object.fromEntries(THEME_DATA.map((t) => [t.id, [t.icon, t.full, t.bg, t.acc]]));
window.THEME_UI = THEME_UI;

const sysLight = window.matchMedia("(prefers-color-scheme: light)");
let theme = localStorage.getItem("fm_theme") || "auto";
if (!THEMES.includes(theme)) theme = "auto";
window.getTheme = () => theme;

function applyTheme() {
  const eff = theme === "auto" ? (sysLight.matches ? "light" : "dark") : theme;
  document.documentElement.dataset.theme = eff;
  /* a meta theme-color sai do próprio token: o CSS é a fonte única das cores */
  const bg = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  if (bg && $("meta-theme")) $("meta-theme").setAttribute("content", bg);
  const info = THEME_UI[theme] || THEME_UI.auto;
  const [icon, label] = info;
  const b = $("theme-btn");
  if (b) {
    b.textContent = icon;
    b.title = `tema: ${label} — toque p/ trocar`;
  }
  if (window.updateThemeUIs) window.updateThemeUIs();
}
window.applyTheme = applyTheme;

function setTheme(t) {
  if (!THEMES.includes(t)) t = "auto";
  const changed = (theme !== t);
  theme = t;
  if (theme === "auto") localStorage.removeItem("fm_theme");
  else localStorage.setItem("fm_theme", theme);
  applyTheme();
  if (changed) {
    for (const p of Object.values(PAGES)) {
      if (p && p.reset) p.reset();
    }
    if (typeof render === "function" && last) {
      render(last);
    }
  }
}
window.setTheme = setTheme;

function cycleTheme() {
  const next = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
  setTheme(next);
}
window.cycleTheme = cycleTheme;

function initTheme() {
  const tb = $("theme-btn");
  if (tb) tb.addEventListener("click", cycleTheme);
  sysLight.addEventListener("change", () => { if (theme === "auto") applyTheme(); });
  applyTheme();
}

/* ---------- gate ---------- */
async function tryToken(t) {
  try {
    const r = await fetch(`/api/ping?token=${encodeURIComponent(t)}`);
    return r.ok;
  } catch (e) {
    return null;   // null = erro de rede (distinto de false = token recusado)
  }
}

function showGate(msg = "") {
  $("gate").classList.add("show");
  $("gate-err").textContent = msg;
  $("tabbar").hidden = true;      /* sem token não há app: some a barra de abas */
  $("cfg-btn").hidden = true;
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

/* ---------- websocket ---------- */
function setConn(cls, txt) {
  const el = $("conn");
  el.className = "conn " + cls;
  $("conn-txt").textContent = txt;
}

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const acc = accId ? `&account=${encodeURIComponent(accId)}` : "";
  ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(token)}${acc}`);
  setConn("", "conectando…");

  ws.onopen = () => { retryMs = 1000; setConn("ok", "ao vivo"); };
  ws.onmessage = (ev) => {
    last = JSON.parse(ev.data);
    scheduleRender();   // coalesce: no máx. 1 render/s (o WS chega ~1-3x/s)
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
/* P&L em dinheiro: ganho continua verde; LOSS vira NEUTRO (cinza), não vermelho */
const clsPnl = (v) => (v > 0 ? "up" : v < 0 ? "loss" : "");
/* Fuso de CUIABÁ (UTC-4, sem horário de verão). Timestamps do MT5 vêm no
   horário do servidor/broker; srvShift converte servidor→Cuiabá a partir do
   próprio payload (sem chutar, e à prova do DST do broker).
   dSrv: timestamp do MT5 → Cuiabá | dReal: epoch real (backend) → Cuiabá. */
const CUIABA_OFF = -4 * 3600;
const SRV_SHIFT_PADRAO = 7 * 3600;                 // broker UTC+3 vs. Cuiabá UTC-4
/* Faixa plausível do deslocamento. Brokers moram entre UTC-5 e UTC+5, então o
   shift cabe em [-1h, +9h]; a folga aqui é generosa DE PROPÓSITO — ela não
   existe para acertar o fuso, existe para barrar amostra absurda (o relógio
   congelado do fim de semana erra por DEZENAS de horas). */
const SRV_SHIFT_MIN = -6 * 3600, SRV_SHIFT_MAX = 14 * 3600;
const shiftOk = (v) => v != null && isFinite(v) && v >= SRV_SHIFT_MIN && v <= SRV_SHIFT_MAX;
/* último shift bom sobrevive ao reload: abrir o app no domingo não pode
   começar de um palpite quando ontem já se sabia o offset de verdade */
const srvShiftSalvo = Number(localStorage.getItem("fm_srv_shift"));
let srvShift = shiftOk(srvShiftSalvo) ? srvShiftSalvo : SRV_SHIFT_PADRAO;
const p2 = (v) => String(v).padStart(2, "0");
const dSrv = (ts) => new Date((ts - srvShift) * 1000);
// dia OPERACIONAL = data crua do servidor/broker (onde o candle D1 vira e o
// mercado fecha/abre) — usado nos separadores do gráfico, como no MT5.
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
  /* o path pode já trazer query (`/api/reports?range=30d`): escolhe o
     separador em vez de plantar um segundo "?" e invalidar a URL */
  const sep = path.includes("?") ? "&" : "?";
  const r = await fetch(`${path}${sep}token=${encodeURIComponent(token)}${acc}`, body ? {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ account: accId, ...body }),
  } : undefined);
  return r.json();
}

/* ---------- seletor de conta (multi-conta) ---------- */
async function initAccounts() {
  try {
    accounts = (await api("/api/accounts")).accounts || [];
  } catch (e) { accounts = []; }
  const sel = $("acc-select");
  if (accounts.length <= 1) {
    sel.hidden = true;
    accId = accounts[0] ? accounts[0].id : "";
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
  sel.onchange = () => switchAccount(sel.value);
}

function switchAccount(id) {
  if (id === accId) return;
  accId = id;
  localStorage.setItem("acc_id", id);
  last = null;
  /* conta nova = nada do que está na tela vale: cada página joga fora o
     cache de sig dela e refaz o que for próprio (o plano de cesta, o status
     de execução). Antes isso era um `rendered = {}` solto aqui dentro. */
  for (const p of Object.values(PAGES)) if (p.reset) p.reset();
  /* A aba ABERTA precisa recarregar agora. As páginas que não vivem do WS
     (Metas, Reports, Diário, Config) só buscam no `enter()`, então o reset
     acima as deixava com a tela da conta ANTERIOR até você sair da aba e
     voltar — o seletor dizia Hantec e a tela mostrava a mesa. As páginas ao
     vivo não têm esse problema (o próximo frame do WS já vem da conta nova),
     e o `enter()` delas é barato ou inexistente. */
  const atual = PAGES[activePage];
  if (atual && atual.enter) atual.enter();
  if (ws) { ws.onclose = null; try { ws.close(); } catch (e) {} }
  connect();
}

/* ---------- roteador de abas ----------
   Hash e não History API: o backend serve o front com StaticFiles(html=true),
   então um refresh em /analise seria 404 sem rota catch-all no FastAPI. Hash
   não pede nada do servidor e continua funcionando offline pelo sw.js.

   Uma página se registra assim (o "framework" inteiro é isto):

     PAGES.trade = {
       label: "Trade", icon: "<svg…>",
       mount() {},          // uma vez, no boot: liga os handlers do DOM
       update(payload) {},  // frame do WS — SÓ na aba ativa
       reset() {},          // troca de conta: limpa o que era da conta velha
       enter() {}, leave() {},   // opcionais
     };

   O ganho não é organizacional: antes o render() redesenhava CSS+IFM+ATR a
   cada tick mesmo com o painel de conta na tela. Agora só a aba viva desenha. */
/* ícone da aba: só o miolo do path, o wrapper é igual pra todas. Mora aqui e
   não no live.js porque toda página registra um — inclusive as que não têm
   nada a ver com os painéis ao vivo. */
const svgIcon = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;

const PAGES = {};
let activePage = "";
let mounted = false;

const pageNames = () => Object.keys(PAGES);

function pageFromHash() {
  const h = (location.hash || "").replace(/^#\/?/, "");
  if (PAGES[h]) return h;
  const saved = localStorage.getItem("fm_page");
  if (PAGES[saved]) return saved;
  /* abrir direto no Config seria estranho: o padrão é a primeira aba da barra */
  return pageNames().find((n) => PAGES[n].tab !== false) || pageNames()[0];
}

function buildTabs() {
  const bar = $("tabbar");
  bar.innerHTML = "";
  for (const name of pageNames()) {
    const p = PAGES[name];
    /* `tab: false` fica FORA da barra e continua sendo rota de verdade — é o
       caso do Config, que mora na engrenagem da topbar. Cinco abas é o que
       cabe no polegar; a sexta espremeria todas. */
    if (p.tab === false) continue;
    const b = document.createElement("button");
    b.dataset.page = name;
    b.type = "button";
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
  /* a engrenagem se acende quando a página dela está ativa: sem isso, o
     Config seria a única tela sem nada indicando onde você está */
  const eng = $("cfg-btn");
  if (eng) eng.classList.toggle("on", !!(PAGES[name] && PAGES[name].tab === false));
  if (location.hash !== `#/${name}`) location.hash = `#/${name}`;

  const p = PAGES[name];
  if (p.enter) p.enter();
  /* a aba estava congelada (não recebia update): desenha o payload atual.
     A ordem importa — o `hidden` já saiu acima, senão clientWidth seria 0 e
     o gráfico do CSS sairia com largura zero. */
  if (last) render(last);
}

function initRouter() {
  buildTabs();
  window.addEventListener("hashchange", () => goTo(pageFromHash()));
  const first = pageFromHash();
  activePage = "";           // força o goTo a rodar de verdade
  goTo(first);
}

/* ---------- render raiz ----------
   Só resolve o fuso e entrega o payload pra aba ativa. O diffing por painel
   (o `sig`) mora em cada página, junto de quem sabe o que é "mudou". */
/* Deslocamento servidor→Cuiabá a partir do cabeçalho de um estado.

   O `ts` (TimeCurrent) é a hora do ÚLTIMO TICK: com o mercado fechado ele
   CONGELA enquanto o relógio do PC continua andando. Quem calculava o shift
   por `ts - ts_local` via o erro crescer hora a hora no fim de semana — num
   domingo de manhã já eram ~40h, e o gráfico do CSS carimbava a abertura do
   dia 16h adiantada (17:00 virava 09:00). Por isso o par que vale é
   `ts_srv` (TimeTradeServer, hora do servidor CALCULADA pelo relógio do PC,
   anda sempre) contra `ts_gmt`: nenhum dos dois congela.

   `ts - ts_local` fica como reserva (exporter antigo, antes do ts_srv) e é
   justamente ele que a faixa de sanidade protege. */
function shiftDoEstado(d) {
  if (!d) return null;
  if (d.ts_srv && d.ts_gmt) {
    const off = Math.round((d.ts_srv - d.ts_gmt) / 1800) * 1800;   // offsets são de 30 em 30min
    return off - CUIABA_OFF;
  }
  if (d.ts && d.ts_local) return d.ts - d.ts_local;
  return null;
}

function syncSrvShift(payload) {
  const s = (payload.state && payload.state.sources) || {};
  for (const k of ["css", "ifm", "atr"]) {
    const v = shiftDoEstado(s[k] && s[k].data);
    if (!shiftOk(v)) continue;          // amostra suspeita: tenta a próxima fonte
    if (v !== srvShift) localStorage.setItem("fm_srv_shift", String(v));
    srvShift = v;
    return;
  }
  // nenhuma fonte confiável: mantém o último shift bom (melhor que embaralhar a tela)
}

// throttle: agrupa as mensagens do WS num render por segundo (calmo, mas fresco)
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
  const p = PAGES[activePage];
  if (p && p.update) p.update(payload);
}

/* ---------- boot ---------- */
/* ---------- atualização do app instalado ----------
   O deploy no servidor não bastava: num PWA instalado, o service worker
   guarda o shell e o navegador só procura versão nova quando NAVEGA. Abrir o
   app pelo ícone é retomar, não navegar — então dava para ficar preso na
   versão antiga indefinidamente enquanto o backend já estava atualizado.

   Aqui: pergunta por versão nova ao abrir e a cada volta pro primeiro plano
   (com trava de 1 min pra não pedir a cada troca de aba). O sw.js já chama
   skipWaiting/claim, então assim que a nova instala ela assume — e o
   `controllerchange` recarrega a tela uma vez. */
if ("serviceWorker" in navigator) {
  let recarregando = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (recarregando) return;      // sem laço de reload
    recarregando = true;
    location.reload();
  });

  navigator.serviceWorker.register("sw.js").then((reg) => {
    let ultima = 0;
    const checar = () => {
      if (document.visibilityState !== "visible") return;
      if (Date.now() - ultima < 60000) return;
      ultima = Date.now();
      reg.update().catch(() => {});   // offline: tenta de novo depois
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
// redimensionar a janela muda a largura da coluna: o `sig` do CSS já carrega
// essa largura, então basta pedir um render (throttled) pra o gráfico refazer
window.addEventListener("resize", scheduleRender);

async function start() {
  await initAccounts();
  if (!mounted) {
    mounted = true;
    for (const p of Object.values(PAGES)) if (p.mount) p.mount();
  }
  $("tabbar").hidden = false;
  $("cfg-btn").hidden = false;
  connect();
}

/* DOMContentLoaded e não execução direta: as páginas se registram na live.js,
   que só carrega DEPOIS deste arquivo — sem esperar, PAGES estaria vazio e a
   barra de abas sairia em branco. */
document.addEventListener("DOMContentLoaded", async () => {
  initTheme();   // antes do gate: vale também na tela do token
  initRouter();
  if (token && (await tryToken(token).catch(() => false))) await start();
  else showGate();
});
