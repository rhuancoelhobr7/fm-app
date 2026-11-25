/* reports.js — página Reports (fase C) — Adaptada para Mesa Proprietária (Prop Firm). */
"use strict";

const RANGES = [
  ["7d", "7d"], ["30d", "30d"], ["90d", "90d"], ["365d", "1a"], ["all", "tudo"],
];

let rpRange = localStorage.getItem("rp_range") || "30d";
let rpData = null;
let rpLoading = false;
let rpErr = "";
let rpTblTab = localStorage.getItem("rp_tbl_tab") || "days";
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

const rpDia = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
const dayLabel = (ts) => `${p2(dSrv(ts).getUTCDate())}/${p2(dSrv(ts).getUTCMonth() + 1)}`;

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

/* ---------- banner de regras da mesa ---------- */
function rpPropBanner(prop) {
  if (!prop || !prop.targets) return "";
  const t = prop.targets, to = prop.totals || {};
  const sb = prop.start_balance || 0;
  const pills = [];
  if (sb) pills.push(`<span>Capital <b>$${fmt(sb, 0)}</b></span>`);
  if (t.daily_limit) pills.push(`<span>Diário ${prop.max_daily_loss_pct}% <b>-$${fmt(t.daily_limit, 0)}</b> (reset 00:00 UTC)</span>`);
  if (t.total_limit) pills.push(`<span>Risk Shield ${prop.max_total_loss_pct}% <b>-$${fmt(t.total_limit, 0)}</b>${to.dd_locked ? " · travado em $50k" : " · trava no inicial"}</span>`);
  if (t.max_trade_loss) pills.push(`<span>Trade máx ${prop.max_trade_loss_pct}% <b>-$${fmt(t.max_trade_loss, 0)}</b></span>`);
  if (t.min_day) pills.push(`<span>Dia válido ≥ <b>$${fmt(t.min_day, 0)}</b> (${prop.min_day_profit_pct}%)</span>`);
  if (prop.consistency_max_day_pct) pills.push(`<span>Consistência <b>&lt; ${prop.consistency_max_day_pct}%</b></span>`);
  if (prop.payout_caps && prop.payout_caps.length) {
    pills.push(`<span>Saques <b>${prop.payout_caps.map((v, i) => `${i + 1}º $${fmt(v, 0)}`).join(" · ")}</b></span>`);
  }
  const stMap = {
    liberado: ["up", "Saque liberado"],
    ok: ["up", "Dentro das regras"],
    atencao: ["warn", "Atenção aos limites"],
    violado: ["dn", "Regra violada"],
    config: ["warn", "Conferir saldo"],
  };
  const [stCl, stTxt] = stMap[prop.status] || ["", prop.status || "Ativo"];
  return `
    <div class="rp-prop-bar">
      <div class="rp-prop-head">
        <div class="rp-prop-title">
          <svg viewBox="0 0 24 24"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
          <b>${prop.firm ? `${prop.firm} · ` : ""}${prop.label}</b>
          <span class="mt-pill ${stCl}">${stTxt}</span>
        </div>
        <span class="tag">${to.valid_days || 0} / ${to.need_days || 0} dias válidos no ciclo</span>
      </div>
      <div class="rp-prop-pills">${pills.join("")}</div>
    </div>`;
}

/* ---------- blocos KPI legíveis (adaptados à mesa proprietária) ---------- */
function rpHeroAndStats(k, days, prop) {
  const sb = (prop && prop.start_balance) || 0;
  const pt = prop && prop.targets ? prop.targets : {};
  const pto = prop && prop.totals ? prop.totals : {};
  const netPct = sb ? (k.net_total / sb) * 100 : null;
  const winFrac = k.trades ? Math.max(0, Math.min(100, (k.wins / k.trades) * 100)) : 0;
  const avgWin = Math.abs(k.avg_win || 0);
  const avgLoss = Math.abs(k.avg_loss || 0);
  const ratioW = (avgWin + avgLoss) > 0 ? (avgWin / (avgWin + avgLoss)) * 100 : 50;

  const parts = [`<span>Bruto <b>${signed(k.gross)}</b></span>`];
  if (k.cost) parts.push(`<span>Custos <b class="loss">${signed(k.cost)}</b></span>`);
  if (k.loose) parts.push(`<span>Avulso <b class="loss">${signed(k.loose)}</b></span>`);

  // Dias válidos no período (usando min_day da mesa)
  const minDay = pt.min_day || 0;
  const validDaysPeriod = minDay ? (days || []).filter((x) => x.net >= minDay).length : 0;
  const negDaysPeriod = (days || []).filter((x) => x.net < 0).length;

  // Consistência no período / ciclo
  const bestDay = (days || []).reduce((m, x) => Math.max(m, x.net), 0);
  const consLim = prop && prop.consistency_max_day_pct ? prop.consistency_max_day_pct : null;
  const bestShare = k.net_total > 0 && bestDay > 0 ? (bestDay / k.net_total) * 100 : null;

  // Drawdown vs limites da mesa
  const ddPctMesa = sb && k.max_dd ? (k.max_dd.money / sb) * 100 : (k.max_dd ? k.max_dd.pct : 0);
  const ddSub = prop && pt.dd_room_total != null
    ? `Folga Shield: $${fmt(pt.dd_room_total, 0)} (piso $${fmt(pto.dd_floor, 0)})`
    : (k.max_dd && k.max_dd.money ? `${rpPct(k.max_dd.pct)} do pico · Recovery ${rpNum(k.recovery)}×` : "Nenhuma queda registrada");

  const card2Title = minDay ? `Dias Válidos (≥ $${fmt(minDay, 0)})` : "Taxa de Acerto";
  const card2Pill = minDay ? `Acerto ${rpPct(k.win_rate)} (${k.wins}G/${k.losses}P)` : `${k.wins}G · ${k.losses}P`;
  const card2Big = minDay ? `${validDaysPeriod} <em class="rp-big-sub">de ${(days || []).length} dias</em>` : rpPct(k.win_rate);
  const card2Meter = minDay && pto.need_days ? Math.min(100, (validDaysPeriod / pto.need_days) * 100) : winFrac;
  const card2Sub = minDay
    ? `${negDaysPeriod} dia(s) negativo(s) no período · meta do ciclo ${pto.need_days || 5}d`
    : "Proporção de operações vencedoras";

  const card3Title = consLim ? `Consistência (Máx. ${consLim}%)` : "Profit Factor";
  const card3Pill = consLim
    ? `Profit Factor ${k.profit_factor == null ? "∞" : rpNum(k.profit_factor)}`
    : `Média ${signed(k.expectancy)}/trade`;
  const card3Big = consLim
    ? (bestShare != null ? `<span class="${bestShare < consLim ? "up" : "warn"}">${rpPct(bestShare)}</span>` : "—")
    : (k.profit_factor == null ? "∞" : rpNum(k.profit_factor));
  const card3Sub = consLim
    ? (bestDay > 0
      ? `Melhor dia: ${signed(bestDay)} · cabe com lucro ≥ $${fmt(bestDay / (consLim / 100), 0)}`
      : "Sem dia positivo no período ainda")
    : (k.profit_factor == null ? "Sem perdas fechadas" : `Retorna ${fmt(k.profit_factor, 2)} para cada 1,00 perdido`);

  const worstVsLim = prop && pt.max_trade_loss && k.worst != null
    ? `Pior ${signed(k.worst)} / teto -$${fmt(pt.max_trade_loss, 0)}`
    : "Extremos em operação única";

  return `
    <div class="rp-hero-grid">
      <div class="rp-kpi hero">
        <div class="rp-kpi-top">
          <span class="rp-kpi-lab">Resultado Líquido</span>
          <span class="rp-kpi-pill">${k.trades} trades${netPct != null ? ` · ${signed(netPct, 2)}% conta` : ""}</span>
        </div>
        <div class="rp-kpi-big ${clsPnl(k.net_total)}">${signed(k.net_total)}</div>
        <div class="rp-kpi-parts">${parts.join("")}</div>
      </div>

      <div class="rp-kpi hero">
        <div class="rp-kpi-top">
          <span class="rp-kpi-lab">${card2Title}</span>
          <span class="rp-kpi-pill">${card2Pill}</span>
        </div>
        <div class="rp-kpi-big">${card2Big}</div>
        <div class="rp-meter"><i class="up" style="width:${card2Meter.toFixed(1)}%"></i></div>
        <div class="rp-kpi-sub">${card2Sub}</div>
      </div>

      <div class="rp-kpi hero">
        <div class="rp-kpi-top">
          <span class="rp-kpi-lab">${card3Title}</span>
          <span class="rp-kpi-pill">${card3Pill}</span>
        </div>
        <div class="rp-kpi-big">${card3Big}</div>
        <div class="rp-kpi-sub">${card3Sub}</div>
      </div>

      <div class="rp-kpi hero">
        <div class="rp-kpi-top">
          <span class="rp-kpi-lab">Drawdown do Período</span>
          <span class="rp-kpi-pill">${rpPct(ddPctMesa)}${sb ? " do capital" : " do pico"}</span>
        </div>
        <div class="rp-kpi-big ${k.max_dd && k.max_dd.money ? "dn" : ""}">${k.max_dd && k.max_dd.money ? signed(-k.max_dd.money) : "0,00"}</div>
        <div class="rp-kpi-sub">${ddSub}</div>
      </div>
    </div>

    <div class="rp-sub-grid">
      <div class="rp-kpi sub">
        <span class="rp-kpi-lab">Média Ganho vs Perda</span>
        <div class="rp-pair-val">
          <b class="up">+${rpNum(k.avg_win)}</b>
          <span class="dim">/</span>
          <b class="loss">-${rpNum(avgLoss)}</b>
        </div>
        <div class="rp-meter split"><i class="up" style="width:${ratioW.toFixed(1)}%"></i></div>
      </div>

      <div class="rp-kpi sub">
        <span class="rp-kpi-lab">Melhor &amp; Pior Trade</span>
        <div class="rp-pair-val">
          <b class="up">${signed(k.best)}</b>
          <span class="dim">/</span>
          <b class="loss">${signed(k.worst)}</b>
        </div>
        <div class="rp-kpi-sub">${worstVsLim}</div>
      </div>

      <div class="rp-kpi sub">
        <span class="rp-kpi-lab">Expectativa &amp; Sequência</span>
        <div class="rp-pair-val">
          <b class="${clsPnl(k.expectancy)}">${signed(k.expectancy)}/tr</b>
          <span class="dim">·</span>
          <span>${k.streak_win}G / ${k.streak_loss}P</span>
        </div>
        <div class="rp-kpi-sub">Acerto ${rpPct(k.win_rate)} · Profit Factor ${k.profit_factor == null ? "∞" : rpNum(k.profit_factor)}</div>
      </div>

      <div class="rp-kpi sub">
        <span class="rp-kpi-lab">Duração dos Trades</span>
        <div class="rp-pair-val">
          <b>${rpDur(k.dur_avg)}</b>
          <span class="dim">média</span>
        </div>
        <div class="rp-kpi-sub">Mediana de ${rpDur(k.dur_med)}</div>
      </div>
    </div>`;
}

function rpEquity(d) {
  const pts = d.equity || [];
  if (pts.length < 2) return `<div class="empty">Sem curva de saldo no período.</div>`;
  const vs = pts.map((p) => p[1]);
  const delta = vs[vs.length - 1] - vs[0];
  return lineChart(pts, { H: 165, color: delta >= 0 ? "var(--indigo)" : "var(--dn)" }) + `
    <div class="eq-legend">
      <span>${dayLabel(pts[0][0])} → ${dayLabel(pts[pts.length - 1][0])}</span>
      <span>Mín ${fmt(Math.min(...vs))} · Máx ${fmt(Math.max(...vs))}</span>
      <b class="${clsPnl(delta)}">${fmt(vs[vs.length - 1])} (${signed(delta)})</b>
    </div>`;
}

function rpFusoTag(d) {
  const h = (d.tz || 0) / 3600;
  const fuso = h === 0 ? "UTC" : `UTC${h > 0 ? "+" : "−"}${fmt(Math.abs(h), Number.isInteger(h) ? 0 : 1)}`;
  const de = d.tz_source === "challenge" ? " · fuso da mesa" : "";
  return `<span class="tag">Corte: ${fuso}${de}</span>`;
}

function rpDaysChart(days, prop) {
  if (!days.length) return `<div class="empty">Nenhum dia operado no período.</div>`;
  const minDay = prop && prop.targets ? prop.targets.min_day : null;
  const larg = Math.min(620, (($("rp-body") || {}).clientWidth || 600) / 2);
  const bars = barChart(days.map((d) => {
    const ccys = (d.baskets || []).slice(0, 3).map((b) => `${b.ccy} ${b.dir === "buy" ? "▲" : "▼"} ${signed(b.pnl)}`).join(" · ");
    return {
      label: rpDia(d.date), value: d.net,
      hint: `${d.date} · ${d.trades} trade(s) · ${signed(d.net)}${minDay && d.net >= minDay ? " · Dia Válido ✓" : ""}${ccys ? ` · ${ccys}` : ""}`,
    };
  }), { H: 155, w: larg });
  return `<div class="rp-scroll">${bars}</div>
    <p class="rp-hint">${minDay ? `Meta de dia válido da mesa: ≥ +$${fmt(minDay, 0)}. ` : ""}Passe o mouse ou toque nas barras para detalhes.</p>`;
}

function rpBaskets(bk) {
  if (!bk.length) return `<div class="empty">Nenhuma cesta registrada no período.</div>`;
  const totCestas = bk.reduce((s, b) => s + b.n, 0);
  const medPernas = bk.reduce((s, b) => s + b.pairs, 0) / Math.max(1, totCestas);
  return hbars(bk.map((b) => ({
    label: `${b.ccy} ${b.dir === "buy" ? "▲" : "▼"}`,
    value: b.net,
    text: `${signed(b.net)} · ${b.n}× · ${rpPct(b.win_rate)}`,
  }))) + `<p class="rp-hint">${totCestas} ciclo(s) de cesta · média de ${rpNum(medPernas, 1)} pares por cesta.</p>`;
}

function rpSidesAndDur(sides, durs) {
  const lados = (sides || []).filter((s) => s.n).map((s) => `
    <div class="rp-side-card">
      <span class="side-${s.dir}">${s.dir === "buy" ? "▲ COMPRAS" : "▼ VENDAS"}</span>
      <b class="${clsPnl(s.net)}">${signed(s.net)}</b>
      <em>${s.n} trades · ${rpPct(s.win_rate)} acerto</em>
    </div>`).join("");

  const usadas = (durs || []).filter((d) => d.n);
  const durHtml = usadas.length
    ? hbars(usadas.map((d) => ({
        label: d.label, value: d.net,
        text: `${signed(d.net)} · ${d.n}× · ${rpPct(d.win_rate)}`,
      })))
    : `<div class="empty">Sem trades fechados.</div>`;

  return `${lados ? `<div class="rp-sides-grid">${lados}</div>` : ""}${durHtml}`;
}

function rpDayCurrencies(d) {
  const bks = d.baskets || [];
  const prs = d.pairs || [];
  const pairsTip = prs.length
    ? `Pares (${prs.length}): ` + prs.map((p) => `${p.symbol} (${signed(p.net)}, ${p.n}×)`).join(", ")
    : "";
  if (bks.length) {
    const shown = bks.slice(0, 3).map((b) => {
      const cls = b.pnl > 0 ? "up" : b.pnl < 0 ? "dn" : "";
      const dir = b.dir === "buy" ? "▲" : "▼";
      return `<span class="rp-ccy-pill ${cls}">${b.ccy} <i>${dir}</i> ${signed(b.pnl)}</span>`;
    }).join("");
    const extra = bks.length > 3 ? `<span class="rp-ccy-pill more">+${bks.length - 3}</span>` : "";
    return `<div class="rp-ccy-pills" title="${pairsTip}">${shown}${extra}</div>`;
  }
  if (prs.length) {
    const shown = prs.slice(0, 3).map((p) => `<span class="rp-ccy-pill ${p.net > 0 ? "up" : p.net < 0 ? "dn" : ""}">${p.symbol} ${signed(p.net)}</span>`).join("");
    return `<div class="rp-ccy-pills" title="${pairsTip}">${shown}</div>`;
  }
  return `<span class="dim">${d.loose ? "Ajuste/taxa" : "—"}</span>`;
}

function rpTablesBlock(days, syms, prop, netTotal) {
  const minDay = prop && prop.targets ? prop.targets.min_day : null;
  const maxTrade = prop && prop.targets ? prop.targets.max_trade_loss : null;
  const daysRows = (days || []).slice().reverse().map((d) => {
    let mesaBadge = "";
    if (minDay) {
      mesaBadge = d.net >= minDay
        ? `<span class="mt-pill up">Válido ✓</span>`
        : d.net < 0 ? `<span class="mt-pill dn">Negativo</span>`
        : `<span class="mt-pill">&lt; $${fmt(minDay, 0)}</span>`;
    }
    const share = netTotal > 0 && d.net > 0 ? `${fmt((d.net / netTotal) * 100, 1)}%` : "—";
    return `
      <tr>
        <td class="nm">${rpDia(d.date)}</td>
        <td class="${clsPnl(d.net)}"><b>${signed(d.net)}</b></td>
        <td class="nm">${rpDayCurrencies(d)}</td>
        ${minDay ? `<td>${mesaBadge}</td><td class="dim">${share}</td>` : ""}
        <td class="dim">${signed(d.cum)}</td>
        <td>${d.trades}</td>
        <td class="dim">${d.wins}/${d.losses}</td>
        <td class="${maxTrade && d.worst <= -maxTrade ? "dn" : "loss"}">${signed(d.worst)}</td>
      </tr>`;
  }).join("");

  const symsRows = (syms || []).map((g) => `
    <tr>
      <td class="nm">${g.symbol}</td>
      <td class="${clsPnl(g.net)}"><b>${signed(g.net)}</b></td>
      <td class="dim">${signed(g.gross)}</td>
      <td class="loss">${signed(g.cost)}</td>
      <td>${g.n}</td>
      <td class="dim">${rpPct(g.win_rate)}</td>
      <td class="dim">${g.pips == null ? "—" : fmt(g.pips, 1)}</td>
    </tr>`).join("");

  const showDays = rpTblTab !== "syms";
  return `
    <div class="rp-tbl-head">
      <h3>Detalhamento</h3>
      <div class="seg-pills" id="rp-tbl-tabs">
        <button type="button" class="seg-btn${showDays ? " on" : ""}" data-tab="days">Por Dia (${(days || []).length})</button>
        <button type="button" class="seg-btn${!showDays ? " on" : ""}" data-tab="syms">Por Par (${(syms || []).length})</button>
      </div>
    </div>
    <div class="rp-tbl" ${showDays ? "" : "hidden"}>
      ${daysRows ? `<table>
        <thead><tr><th>Dia</th><th>Líquido</th><th>Moeda(s)</th>${minDay ? "<th>Mesa</th><th>% Total</th>" : ""}<th>Acum.</th><th>#</th><th>G/P</th><th>Pior Trade</th></tr></thead>
        <tbody>${daysRows}</tbody>
      </table>` : `<div class="empty">Nenhum dia operado.</div>`}
    </div>
    <div class="rp-tbl" ${!showDays ? "" : "hidden"}>
      ${symsRows ? `<table>
        <thead><tr><th>Par</th><th>Líquido</th><th>Bruto</th><th>Custo</th><th>#</th><th>Acerto</th><th>Pips</th></tr></thead>
        <tbody>${symsRows}</tbody>
      </table>` : `<div class="empty">Sem pares no período.</div>`}
    </div>`;
}

/* ---------- render ---------- */
function rpRender() {
  const root = $("rp-body");
  if (!root) return;

  $("rp-ranges").querySelectorAll("button").forEach((b) => {
    b.classList.toggle("on", b.dataset.r === rpRange);
  });

  if (rpErr) { root.innerHTML = `<div class="empty">${rpErr}</div>`; return; }
  if (!rpData) { root.innerHTML = `<div class="empty">${rpLoading ? "Carregando estatísticas…" : "—"}</div>`; return; }
  if (!rpData.ok) {
    root.innerHTML = `<div class="empty">Sem histórico ainda.<br>
      <span class="rp-note">O serviço <b>AccountExport</b> precisa estar rodando com a
      versão que escreve <code>history_state.json</code>.</span></div>`;
    return;
  }

  const d = rpData, k = d.kpi, prop = d.prop || null;
  const rec = d.reconcile || {};
  const aviso = rec.ok === false ? `
    <div class="rp-warn">
      <b>Atenção: os números não fecham com o saldo atual.</b>
      Soma do histórico: ${fmt(rec.expected)} · Saldo real: ${fmt(rec.actual)}
      (diferença de <b>${signed(rec.diff)}</b>). Pode haver lançamento ainda não exportado.
    </div>` : rec.ok === null && d.complete === false ? `
    <div class="rp-warn dim">
      Histórico parcial (recortado por janela de dias): útil para comparar períodos, mas não fecha o saldo completo.
    </div>` : "";

  root.innerHTML = `
    ${aviso}
    ${rpPropBanner(prop)}
    ${rpHeroAndStats(k, d.days || [], prop)}

    <div class="rp-bento-2">
      <div class="rp-panel">
        <div class="rp-panel-head">
          <h3>Evolução do Saldo</h3>
          <span class="tag">Curva líquida</span>
        </div>
        ${rpEquity(d)}
      </div>

      <div class="rp-panel">
        <div class="rp-panel-head">
          <h3>Resultado por Dia</h3>
          ${rpFusoTag(d)}
        </div>
        ${rpDaysChart(d.days || [], prop)}
      </div>
    </div>

    <div class="rp-bento-2">
      <div class="rp-panel">
        <div class="rp-panel-head">
          <h3>Desempenho por Cesta</h3>
          <span class="tag">Moeda × Direção</span>
        </div>
        ${rpBaskets(d.baskets || [])}
      </div>

      <div class="rp-panel">
        <div class="rp-panel-head">
          <h3>Direção &amp; Duração</h3>
          <span class="tag">Perfil operacional</span>
        </div>
        ${rpSidesAndDur(d.sides || [], d.durations || [])}
      </div>
    </div>

    <div class="rp-bento-2">
      <div class="rp-panel">
        <div class="rp-panel-head">
          <h3>Melhores Horários</h3>
          <span class="tag">Hora de abertura</span>
        </div>
        ${heatmap((d.hours || {}).cells || [])}
        <p class="rp-hint">Verde = lucro, vermelho = prejuízo. Mais intenso = maior impacto financeiro.</p>
      </div>

      <div class="rp-panel">
        ${rpTablesBlock(d.days || [], d.symbols || [], prop, k.net_total)}
      </div>
    </div>`;

  const tblTabs = $("rp-tbl-tabs");
  if (tblTabs) {
    tblTabs.querySelectorAll("button").forEach((b) => {
      b.onclick = () => {
        rpTblTab = b.dataset.tab;
        localStorage.setItem("rp_tbl_tab", rpTblTab);
        rpRender();
      };
    });
  }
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

  update() {},
};
