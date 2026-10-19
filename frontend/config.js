/* config.js — página Config (fase E).

   Recolhe o que estava espalhado (tema no topo, token no gate, contas só no
   accounts.json) e acrescenta o que faltava: o **diagnóstico**.

   O motivo do diagnóstico existir: até aqui, descobrir por que um painel diz
   DESATUALIZADO exigia entrar no servidor e olhar a data do arquivo. Agora a
   idade de cada estado, qual terminal serve os dados, qual serve as ordens e
   como está a execução cabem numa tela.

   Config não fica na barra de abas — mora na engrenagem da topbar, do lado do
   tema e do seletor de conta, que é onde ela já estava de fato. */
"use strict";

let cfData = null;
let cfLoading = false;
let cfErr = "";

/* Versão do shell que ESTE aparelho carregou. Vem do nome do cache do
   service worker — é o único lugar onde a versão do front existe de fato. */
let cfCache = "";
if ("caches" in window) {
  caches.keys().then((ks) => {
    const c = ks.find((k) => k.startsWith("fmapp-shell-"));
    if (c) { cfCache = c.replace("fmapp-shell-", ""); cfRender(); }
  }).catch(() => {});
}

/* ---------- busca ---------- */
async function cfLoad(force = false) {
  if (cfLoading) return;
  if (!force && cfData) return;
  cfLoading = true; cfErr = "";
  cfRender();
  try {
    cfData = await api("/api/diag");
  } catch (e) {
    cfErr = "Não deu para carregar o diagnóstico.";
  }
  cfLoading = false;
  cfRender();
}

/* ---------- blocos ---------- */
const CF_FONTES = [["css", "CSS"], ["ifm", "IFM"], ["atr", "ATR"]];

function cfIdade(s) {
  if (s == null) return "—";
  if (s < 90) return `${Math.round(s)}s`;
  if (s < 5400) return `${Math.round(s / 60)}min`;
  if (s < 172800) return `${(s / 3600).toFixed(1)}h`;
  return `${(s / 86400).toFixed(1)}d`;
}

function cfLinha(lab, valor, cl, sub) {
  return `<div class="cf-row">
    <span class="cf-lab">${lab}</span>
    <span class="cf-val ${cl || ""}">${valor}</span>
    ${sub ? `<span class="cf-sub">${sub}</span>` : ""}
  </div>`;
}

function cfConta(a, limites) {
  const fontes = CF_FONTES.map(([k, lab]) => {
    const f = (a.sources || {})[k] || {};
    const cl = !f.ok ? "dn" : f.stale ? "warn" : "up";
    const txt = !f.ok ? "sem dados" : f.stale ? `parado há ${cfIdade(f.age_s)}` : `ao vivo · ${cfIdade(f.age_s)}`;
    return cfLinha(lab, txt, cl, `limite ${limites[k]}s`);
  }).join("");

  const h = a.history || {};
  const hist = !h.ok
    ? cfLinha("Histórico", "sem arquivo", "warn",
        "recompile o AccountExport e re-adicione o serviço")
    : cfLinha("Histórico", `${h.deals_total} deals · ${cfIdade(h.age_s)}`, "up",
        h.complete ? "completo — dá para conferir com o saldo" : "recortado");

  /* O offset do servidor é a causa mais provável de "meu dia não bateu": o
     deal do MT5 vem no relógio do broker (UTC+2/+3) e a mesa conta em UTC.
     Ver o número aqui transforma adivinhação em conferência. */
  const off = a.server_utc_offset;
  const fuso = cfLinha("Fuso do servidor",
    off == null ? "não detectado" : `UTC${off >= 0 ? "+" : "−"}${Math.abs(off / 3600)}`,
    off == null ? "warn" : "up",
    off == null ? "o dia sai no calendário do broker" : "usado p/ cortar o dia da mesa");

  const ex = a.exec || {};
  return `<div class="cf-card">
    <div class="cf-c-head">
      <b>${a.label}</b>
      <span class="mt-pill ${a.connected ? "up" : "dn"}">${a.connected ? "conectada" : "offline"}</span>
    </div>
    <div class="cf-c-sub">${a.login ? `${a.login} · ${a.server || "—"}` : "sem conta lida"}</div>

    ${fontes}
    ${hist}
    ${fuso}
    ${cfLinha("Execução", ex.exec_enabled ? "habilitada" : "só dry-run",
        ex.exec_enabled ? "warn" : "", `risco máx. ${cfData.max_risk_pct}%`)}
    ${cfLinha("Kill switch", ex.kill ? "LIGADO" : "desligado", ex.kill ? "dn" : "up",
        ex.kill ? "nenhuma ordem passa" : "")}

    <div class="cf-dirs">
      ${a.data_dir || a.trade_dir ? `
        <div><label>dados (indicadores)</label><code>${a.data_dir || "—"}</code></div>
        ${a.split
          ? `<div><label>ordens e conta</label><code>${a.trade_dir || "—"}</code></div>`
          : `<div class="cf-same">o mesmo terminal faz os dois papéis</div>`}`
      : `<div class="cf-same">sem pasta configurada${
          cfData.mock ? " (normal em MOCK=1)" : " — veja MT5_FILES_DIR no .env"}</div>`}
    </div>
  </div>`;
}

/* ---------- render ---------- */
function cfRender() {
  const root = $("cf-body");
  if (!root) return;

  if (cfErr) { root.innerHTML = `<div class="empty">${cfErr}</div>`; return; }
  if (!cfData) { root.innerHTML = `<div class="empty">${cfLoading ? "Carregando…" : "—"}</div>`; return; }

  const lim = cfData.stale_limits || {};
  const temaAtual = THEME_UI[theme] ? THEME_UI[theme][1] : theme;

  root.innerHTML = `
    ${cfData.mock ? `<div class="rp-warn dim">Backend em <b>MOCK=1</b>: todos os
      números vêm de <code>backend/mock/</code>, nada é real.</div>` : ""}

    <h3 class="rp-h">Versão</h3>
    <div class="rp-block">
      ${cfLinha("Backend", cfData.version || "?", "", "commit rodando no servidor")}
      ${cfLinha("Este aparelho", cfCache || "?", "", "cache do app instalado")}
      <p class="rp-note">Se o backend está num commit novo e o aparelho não,
        o app instalado ficou preso no cache. Ele agora procura versão nova ao
        abrir e a cada volta pro primeiro plano; forçar dá para fazer fechando
        e reabrindo o app.</p>
    </div>

    <h3 class="rp-h">Aparência &amp; Temas de Cor</h3>
    <div class="rp-block">
      <div class="cf-inline">
        <span>Tema ativo: <b>${temaAtual}</b></span>
        <button type="button" class="mini" id="cf-theme">próximo ↻</button>
      </div>
      <div class="cf-theme-grid">
        ${(window.THEME_DATA || []).map((t) => {
          const isAct = (theme === t.id);
          return `<button type="button" class="cf-theme-btn${isAct ? " on" : ""}" data-th="${t.id}" title="${t.desc}">
            <span class="cf-theme-swatch" style="--sw-bg:${t.bg};--sw-acc:${t.acc}"></span>
            <span class="cf-theme-lbl">${t.icon} ${t.name}</span>
          </button>`;
        }).join("")}
      </div>
      <p class="rp-note">Tons para todo o app e especialmente para o gráfico CSS (em janela e tela cheia): azul midnight, laranja sunset, grafite escuro, esmeralda matrix, roxo ametista ou claro. "Automático" segue o sistema.</p>
    </div>

    <h3 class="rp-h">Contas e terminais</h3>
    <div class="rp-block">
      ${(cfData.accounts || []).map((a) => cfConta(a, lim)).join("")}
      <p class="rp-note">Somar ou mudar terminal é pela linha de comando —
        <code>deploy/mt5-add-account.sh</code> (terminal novo) ou
        <code>deploy/add_account.py --discover</code> (terminal que já existe).
        Editar caminho por aqui só faria sentido com o app rodando na mesma
        máquina, e um caminho errado derruba a leitura inteira.</p>
    </div>

    <h3 class="rp-h">Acesso</h3>
    <div class="rp-block">
      <div class="cf-inline">
        <span>Token guardado neste aparelho</span>
        <button type="button" class="mini" id="cf-logout">esquecer</button>
      </div>
      <p class="rp-note">Esquecer o token faz o app pedir de novo na próxima
        abertura. Não muda nada no servidor.</p>
    </div>

    <div class="mt-acts">
      <button type="button" class="ghost" id="cf-reload">Atualizar diagnóstico</button>
      <button type="button" class="ghost danger" id="cf-force-pwa">Limpar Cache &amp; Forçar Atualização PWA ↻</button>
    </div>`;

  $("cf-theme").onclick = () => { cycleTheme(); cfRender(); };
  root.querySelectorAll(".cf-theme-btn").forEach((b) => {
    b.onclick = () => {
      if (window.handleThemeSelect) window.handleThemeSelect(b.dataset.th);
      else if (window.setTheme) window.setTheme(b.dataset.th);
      cfRender();
    };
  });
  $("cf-reload").onclick = () => { cfData = null; cfLoad(true); };
  const pwaBtn = $("cf-force-pwa");
  if (pwaBtn) {
    pwaBtn.onclick = () => {
      if (!confirm("Limpar todo o cache do app e recarregar a versão mais recente?")) return;
      if (window.forceAppUpdate) window.forceAppUpdate();
    };
  }
  $("cf-logout").onclick = () => {
    if (!confirm("Esquecer o token neste aparelho?")) return;
    localStorage.removeItem("app_token");
    location.reload();
  };
}

/* ---------- registro ----------
   `tab: false` mantém Config fora da barra: cinco abas é o que cabe no polegar,
   e a engrenagem da topbar já era o lugar dela. O roteador continua conhecendo
   a rota, então `#/config` e o refresh funcionam igual. */
PAGES.config = {
  label: "Config",
  icon: svgIcon(`<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0
    1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1A1.6 1.6 0 0 0
    9 19.4a1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3
    a2 2 0 1 1 0-4h.1A1.6 1.6 0 0 0 4.6 9a1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0
    0 0 1.8.3H9a1.6 1.6 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2
    2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8V9a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0
    0-1.5 1z"/>`),
  live: false,
  tab: false,

  mount() { $("cfg-btn").onclick = () => goTo("config"); },

  reset() { cfData = null; },

  enter() { cfLoad(); },

  update() {},
};
