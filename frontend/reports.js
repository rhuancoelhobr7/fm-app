/* reports.js — página Reports (fase C).

   Responde "como eu opero", não "estou passando no desafio" — regra de mesa é
   a página Metas. A conta toda vem pronta do backend (`/api/reports`): aqui
   só se desenha. Isso não é preguiça, é o que evita duas implementações da
   mesma estatística divergindo (o motor de Metas usa a mesma agregação).

   `live: false`: a página não recebe os frames do WebSocket. Buscar de novo a
   cada 300ms uma estatística de 90 dias não faria sentido; ela carrega ao
   entrar na aba e no botão de atualizar. */
"use strict";

const RANGES = [
  ["7d", "7d"], ["30d", "30d"], ["90d", "90d"], ["365d", "1a"], ["all", "tudo"],
];

let rpRange = localStorage.getItem("rp_range") || "30d";
let rpData = null;
let rpLoading = false;
let rpErr = "";
/* recarrega ao voltar pra aba se passou disto — segurar o valor velho por
   horas seria pior que uma busca a mais */
const RP_TTL_MS = 60000;
let rpAt = 0;

/* ---------- formatação local ---------- */
const rpPct = (v) => (v == null ? "—" : fmt(v, 1) + "%");
const rpNum = (v, d = 2) => (v == null ? "—" : fmt(v, d));

function rpDur(s) {
  if (s == null) return "—";
  if (s < 60) return `${Math.round(s)}s`;
  if (s < 3600) return `${Math.round(s / 60)}min`;
  if (s < 86400) return `${(s / 3600).toFixed(1)}h`;
  return `${(s / 86400).toFixed(1)}d`;
}

/* "2026-08-17" -> "17/08". Corta a string em vez de criar Date: `new
   Date("2026-08-17")` é interpretado como UTC e num fuso negativo volta um
   dia — o rótulo sairia trocado. */
const rpDia = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

/* ---------- busca ---------- */
async function rpLoad(force = false) {
  if (rpLoading) return;
  if (!force && rpData && Date.now() - rpAt < RP_TTL_MS) return;
  rpLoading = true; rpErr = "";
  rpRender();
  try {
    const r = await api(`/api/reports?range=${encodeURIComponent(rpRange)}`);
    if (r && r.detail) throw new Error(r.detail);
    rpData = r; rpAt = Date.now();
  } catch (e) {
    rpErr = "Não deu para carregar o histórico.";
  }
  rpLoading = false;
  rpRender();
}

function rpSetRange(v) {
  if (v === rpRange) return;
  rpRange = v;
  localStorage.setItem("rp_range", v);
  rpData = null;
  rpLoad(true);
}

/* ---------- blocos ---------- */

function rpTiles(k) {
  /* Ordem por importância de leitura: quanto rendeu, com que consistência,
     quanto custou o susto. O grande é o net_total (trades + custo avulso),
     que é o que bate com a soma da tabela de dias mais abaixo. */
  /* O subtítulo do Líquido tem que EXPLICAR o número grande, e o grande é o
     net_total. Como `cost` passou a ser só o custo das pernas, o avulso vira
     uma terceira parcela visível: bruto + custo + avulso = líquido, conferível
     de cabeça. Antes o avulso vinha escondido dentro do "custo", e quem
     dividisse o líquido pelo nº de trades não achava o "Por trade" ao lado —
     porque a expectativa roda no líquido dos TRADES, sem o avulso. */
  const partes = [`bruto ${signed(k.gross)}`];
  if (k.cost) partes.push(`custo ${signed(k.cost)}`);
  if (k.loose) partes.push(`avulso ${signed(k.loose)}`);
  const t = [
    ["Líquido", signed(k.net_total), clsPnl(k.net_total),
      partes.length > 1 ? partes.join(" · ") : ""],
    ["Trades", String(k.trades), "", k.abertos ? `${k.abertos} ainda aberto(s)` : ""],
    ["Acerto", rpPct(k.win_rate), "", `${k.wins}G / ${k.losses}P${k.zeros ? ` / ${k.zeros}=` : ""}`],
    ["Profit factor", rpNum(k.profit_factor), "",
      k.profit_factor == null ? "sem perdas no período" : "ganho ÷ perda"],
    /* expectativa roda no líquido dos TRADES (sem avulso): custo avulso não
       tem "acerto" nem se divide por operação. Dizer isso no rótulo evita a
       conta que não fecha com o Líquido acima. */
    ["Por trade", signed(k.expectancy), clsPnl(k.expectancy),
      k.loose ? "expectativa · sem avulso" : "expectativa"],
    ["Média G/P", `${rpNum(k.avg_win)} / ${rpNum(k.avg_loss)}`, "", "ganho · perda"],
    ["Melhor / pior", `${signed(k.best)} / ${signed(k.worst)}`, "", "trade isolado"],
    ["Sequência", `${k.streak_win}G · ${k.streak_loss}P`, "", "maior seguida"],
    ["Drawdown", signed(-k.max_dd.money), k.max_dd.money ? "loss" : "",
      k.max_dd.money ? `${rpPct(k.max_dd.pct)} do pico` : "sem queda"],
    ["Recovery", rpNum(k.recovery), "", "lucro ÷ drawdown"],
    ["Duração", rpDur(k.dur_avg), "", `mediana ${rpDur(k.dur_med)}`],
  ];
  return `<div class="rp-tiles">` + t.map(([lab, val, cl, sub]) => `
    <div class="rp-tile">
      <label>${lab}</label>
      <b class="${cl || ""}">${val}</b>
      ${sub ? `<span>${sub}</span>` : ""}
    </div>`).join("") + `</div>`;
}

/* rótulo de data a partir de epoch do servidor (mesmo fuso do resto do app) */
const dayLabel = (ts) => `${p2(dSrv(ts).getUTCDate())}/${p2(dSrv(ts).getUTCMonth() + 1)}`;

function rpEquity(d) {
  const pts = d.equity || [];
  if (pts.length < 2) return `<div class="empty">Sem curva no período.</div>`;
  const vs = pts.map((p) => p[1]);
  return lineChart(pts, { H: 150 }) + `
    <div class="eq-legend">
      <span>${dayLabel(pts[0][0])} → ${dayLabel(pts[pts.length - 1][0])}</span>
      <span>min ${fmt(Math.min(...vs))} · max ${fmt(Math.max(...vs))}</span>
      <span>${fmt(vs[vs.length - 1])}</span>
    </div>`;
}

function rpDays(days) {
  if (!days.length) return `<div class="empty">Nenhum dia operado no período.</div>`;
  /* a largura do container entra no gráfico: o barChart não mede DOM, e sem
     isso poucas barras deixavam metade do bloco em branco (ver charts.js) */
  const larg = ($("rp-body") || {}).clientWidth || 0;
  const bars = barChart(days.map((d) => ({
    label: rpDia(d.date), value: d.net,
    hint: `${d.date} · ${d.trades} trade(s) · ${signed(d.net)}`,
  })), { H: 130, w: larg });

  const linhas = days.slice().reverse().map((d) => `
    <tr>
      <td class="nm">${rpDia(d.date)}</td>
      <td class="${clsPnl(d.net)}">${signed(d.net)}</td>
      <td class="dim">${signed(d.cum)}</td>
      <td>${d.trades}</td>
      <td class="dim">${d.wins}/${d.losses}</td>
      <td class="up">${signed(d.best)}</td>
      <td class="loss">${signed(d.worst)}</td>
      <td class="dim">${rpDur(d.dur_avg)}</td>
    </tr>`).join("");

  return `<div class="rp-scroll">${bars}</div>
    <div class="rp-tbl">
      <table>
        <thead><tr><th>dia</th><th>líquido</th><th>acum.</th><th>#</th>
          <th>G/P</th><th>melhor</th><th>pior</th><th>dur.</th></tr></thead>
        <tbody>${linhas}</tbody>
      </table>
    </div>`;
}

function rpBaskets(bk) {
  if (!bk.length) return `<div class="empty">Nenhuma cesta no período.</div>`;
  return hbars(bk.map((b) => ({
    label: `${b.ccy} ${b.dir === "buy" ? "▲" : "▼"}`,
    value: b.net,
    text: `${signed(b.net)} · ${b.n}× · ${rpPct(b.win_rate)}`,
  }))) + `<p class="rp-note">Cesta = (moeda, direção), agrupada por dia —
    é o ciclo da estratégia. <b>${bk.reduce((s, b) => s + b.n, 0)}</b> cestas,
    média de ${rpNum(bk.reduce((s, b) => s + b.pairs, 0) / Math.max(1, bk.reduce((s, b) => s + b.n, 0)), 1)} pernas.</p>`;
}

function rpSymbols(syms, sides) {
  if (!syms.length) return `<div class="empty">Sem pares no período.</div>`;
  const lado = sides.filter((s) => s.n).map((s) => `
    <span class="rp-side">
      <i class="side-${s.dir}">${s.dir === "buy" ? "▲ BUY" : "▼ SELL"}</i>
      <b class="${clsPnl(s.net)}">${signed(s.net)}</b>
      <em>${s.n}× · ${rpPct(s.win_rate)}</em>
    </span>`).join("");

  const linhas = syms.map((g) => `
    <tr>
      <td class="nm">${g.symbol}</td>
      <td class="${clsPnl(g.net)}">${signed(g.net)}</td>
      <td class="dim">${signed(g.gross)}</td>
      <td class="loss">${signed(g.cost)}</td>
      <td>${g.n}</td>
      <td class="dim">${rpPct(g.win_rate)}</td>
      <td class="dim">${g.pips == null ? "—" : fmt(g.pips, 1)}</td>
    </tr>`).join("");

  return `${lado ? `<div class="rp-sides">${lado}</div>` : ""}
    <div class="rp-tbl">
      <table>
        <thead><tr><th>par</th><th>líquido</th><th>bruto</th><th>custo</th>
          <th>#</th><th>acerto</th><th>pips</th></tr></thead>
        <tbody>${linhas}</tbody>
      </table>
    </div>`;
}

function rpDurations(durs) {
  const usadas = durs.filter((d) => d.n);
  if (!usadas.length) return `<div class="empty">Sem trades fechados no período.</div>`;
  return hbars(usadas.map((d) => ({
    label: d.label, value: d.net,
    text: `${signed(d.net)} · ${d.n}× · ${rpPct(d.win_rate)}`,
  })));
}

/* ---------- render ---------- */
/* Em que calendário estes dias foram somados.

   Não é detalhe: mudar a meia-noite não muda um centavo do total, mas muda
   TODAS as linhas — o melhor dia, quantos dias você operou, quais contam para
   a mesa. Quando o Reports cortava o dia em UTC fixo e o Metas cortava no
   fuso do desafio, as duas telas mostravam dias diferentes do mesmo dinheiro
   e não havia nada na tela explicando por quê. Agora o padrão é o fuso do
   desafio, e a tela diz qual é. */
function rpFuso(d) {
  const h = (d.tz || 0) / 3600;
  const fuso = h === 0 ? "UTC" : `UTC${h > 0 ? "+" : "−"}${fmt(Math.abs(h), Number.isInteger(h) ? 0 : 1)}`;
  const de = d.tz_source === "challenge" ? " (o do seu desafio)"
    : d.tz_source === "query" ? " (escolhido na URL)" : "";
  return `<p class="rp-note">O dia corta à meia-noite de <b>${fuso}</b>${de}.
    Mudar isso não muda o total do período — muda em qual linha cada trade cai,
    e com ele o melhor dia e a contagem de dias.</p>`;
}

function rpRender() {
  const root = $("rp-body");
  if (!root) return;

  $("rp-ranges").querySelectorAll("button").forEach((b) => {
    b.classList.toggle("on", b.dataset.r === rpRange);
  });

  if (rpErr) { root.innerHTML = `<div class="empty">${rpErr}</div>`; return; }
  if (!rpData) { root.innerHTML = `<div class="empty">${rpLoading ? "Carregando…" : "—"}</div>`; return; }
  if (!rpData.ok) {
    root.innerHTML = `<div class="empty">Sem histórico ainda.<br>
      <span class="rp-note">O serviço <b>AccountExport</b> precisa estar rodando com a
      versão que escreve <code>history_state.json</code>.</span></div>`;
    return;
  }

  const d = rpData, k = d.kpi;
  const rec = d.reconcile || {};
  /* Conferência: se a soma dos lançamentos não dá o saldo, tem cobrança que o
     app não está lendo — e aí toda estatística abaixo está por baixo. Dizer
     isso é obrigatório; mostrar número errado com confiança, não. */
  const aviso = rec.ok === false ? `
    <div class="rp-warn">
      <b>Os números não fecham com o saldo.</b>
      Somando tudo dá ${fmt(rec.expected)}, mas a conta tem ${fmt(rec.actual)}
      — diferença de <b>${signed(rec.diff)}</b>. Tem lançamento que o app não está
      lendo, então o líquido abaixo está incompleto.
    </div>` : rec.ok === null && d.complete === false ? `
    <div class="rp-warn dim">
      Histórico incompleto (recortado por dias ou pelo teto de deals): dá para
      comparar períodos, mas não para conferir contra o saldo.
    </div>` : "";

  root.innerHTML = `
    ${aviso}
    ${rpTiles(k)}
    <h3 class="rp-h">Saldo</h3>
    <div class="rp-block">${rpEquity(d)}</div>
    <h3 class="rp-h">Por dia</h3>
    <div class="rp-block">${rpDays(d.days || [])}${rpFuso(d)}</div>
    <h3 class="rp-h">Por cesta</h3>
    <div class="rp-block">${rpBaskets(d.baskets || [])}</div>
    <h3 class="rp-h">Por par e direção</h3>
    <div class="rp-block">${rpSymbols(d.symbols || [], d.sides || [])}</div>
    <h3 class="rp-h">Quando eu ganho</h3>
    <div class="rp-block">
      ${heatmap((d.hours || {}).cells || [])}
      <p class="rp-note">Hora de <b>abertura</b> — é quando eu decidi entrar.
        Célula vazia é dia/hora sem trade.</p>
    </div>
    <h3 class="rp-h">Por duração</h3>
    <div class="rp-block">${rpDurations(d.durations || [])}</div>`;
}

/* ---------- registro ---------- */
PAGES.reports = {
  label: "Reports",
  icon: svgIcon(`<path d="M5 3h9l5 5v13H5z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/>`),
  live: false,

  mount() {
    const bar = $("rp-ranges");
    bar.innerHTML = RANGES.map(([v, lab]) =>
      `<button type="button" data-r="${v}">${lab}</button>`).join("");
    bar.querySelectorAll("button").forEach((b) => {
      b.onclick = () => rpSetRange(b.dataset.r);
    });
    $("rp-reload").onclick = () => rpLoad(true);
  },

  reset() { rpData = null; rpAt = 0; },

  enter() { rpLoad(); },

  /* live:false — a página não desenha com frame do WS. O update existe só
     porque o roteador chama update() ao entrar na aba; ignorar é o certo. */
  update() {},
};
