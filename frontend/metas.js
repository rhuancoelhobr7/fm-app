/* metas.js — página Metas (fase D).

   Cadastro dos desafios de mesa e a tradução das regras deles em **o que eu
   tenho que fazer hoje**. Como no Reports, a conta vem pronta do backend
   (`goals.py`); aqui só se desenha e se edita o formulário.

   Ela NÃO bloqueia execução nem dimensiona ordem — decisão registrada na
   §5.4 do ECOSSISTEMA.md. O que existe é cálculo. */
"use strict";

let mtStates = [];
let mtChallenges = [];
let mtPresets = [];
/* Qual desafio está aberto é escolha POR CONTA: com a mesa numa conta e a
   corretora noutra, o desafio que faz sentido abrir muda junto com o seletor
   do topo. Lida na hora do uso porque o `accId` só existe depois do boot. */
const mtSelKey = () => `mt_sel_${accId || "main"}`;
let mtSel = "";
let mtLoading = false;
let mtErr = "";
let mtConta = "";           /* rótulo da conta a que esta lista pertence */
/* Quantas contas existem, dito pelo BACKEND e não pelo `accounts` do core: o
   roteador pode entrar na aba antes de o `initAccounts()` responder, e nesse
   render `accounts` ainda está vazio — as marcas de vínculo sumiam justamente
   no primeiro desenho, que é o que se vê. */
let mtContasTotal = 1;
let mtForm = null;          /* desafio em edição, ou null quando fechado */
const MT_TTL_MS = 30000;
let mtAt = 0;

const MT_STATUS = {
  liberado: ["up", "saque liberado"],
  ok: ["", "em dia"],
  atencao: ["warn", "atenção"],
  /* "config" vem antes de "violado": saldo inicial que não bate com a conta
     faz o drawdown acusar quebra que não existe, e mandar fechar posição por
     causa disso seria o pior conselho possível. */
  config: ["warn", "conferir saldo"],
  violado: ["dn", "violado"],
};

/* ---------- busca ---------- */
async function mtLoad(force = false) {
  if (mtLoading) return;
  if (!mtSel) mtSel = localStorage.getItem(mtSelKey()) || "";
  if (!force && mtStates.length && Date.now() - mtAt < MT_TTL_MS) return;
  mtLoading = true; mtErr = "";
  mtRender();
  try {
    const r = await api("/api/goals");
    mtChallenges = r.challenges || [];
    mtStates = r.states || [];
    mtConta = r.account_label || "";
    mtContasTotal = r.accounts_total || 1;
    mtAt = Date.now();
    if (!mtStates.some((s) => s.id === mtSel)) mtSel = (mtStates[0] || {}).id || "";
  } catch (e) {
    mtErr = "Não deu para carregar os desafios.";
  }
  mtLoading = false;
  mtRender();
}

async function mtPresetsLoad() {
  if (mtPresets.length) return;
  try { mtPresets = (await api("/api/goals/presets")).presets || []; } catch (e) { /* segue sem */ }
}

async function mtSave(ch) {
  try {
    const r = await api("/api/goals", ch);
    if (!r.ok) throw new Error(r.detail || "erro");
    mtForm = null;
    mtSel = ch.id;
    localStorage.setItem(mtSelKey(), mtSel);
    await mtLoad(true);
  } catch (e) {
    mtErr = "Não deu para salvar.";
    mtRender();
  }
}

async function mtDelete(id) {
  if (!confirm("Apagar este desafio? O histórico de trades não é afetado.")) return;
  try {
    await fetch(`/api/goals/${encodeURIComponent(id)}?token=${encodeURIComponent(token)}`,
      { method: "DELETE" });
  } catch (e) { /* a recarga mostra a verdade */ }
  mtSel = "";
  await mtLoad(true);
}

/* ---------- faixa "hoje" ---------- */
const mtCel = (lab, val, cl, sub) => `
  <div class="mt-cel">
    <label>${lab}</label>
    <b class="${cl || ""}">${val}</b>
    ${sub ? `<span>${sub}</span>` : ""}
  </div>`;

function mtToday(st) {
  const t = st.targets, to = st.totals;
  const cel = mtCel;

  return `<div class="mt-today">
    ${cel("Hoje", signed(to.today), clsPnl(to.today),
        to.floating ? `flutuante ${signed(to.floating)}` : "fechado")}
    ${cel("Meta do dia", t.day_target == null ? "—" : fmt(t.day_target), "",
        t.min_day ? `dia válido ≥ ${fmt(t.min_day)}` : "")}
    ${cel("Teto do dia", t.day_cap == null ? "—" : fmt(t.day_cap), "warn",
        t.day_cap == null ? "sem regra de consistência" : "acima disso, atrasa o saque")}
    ${cel("Stop do dia", t.day_stop == null ? "—" : fmt(t.day_stop), "dn", "sugerido")}
    ${cel("Folga do dia", t.dd_room_today == null ? "—" : fmt(t.dd_room_today),
        t.dd_room_today != null && t.dd_room_today <= 0 ? "dn" : "",
        to.daily_floor != null ? `piso dia ${fmt(to.daily_floor)}` : "limite diário")}
    ${cel("Folga total", t.dd_room_total == null ? "—" : fmt(t.dd_room_total),
        t.dd_room_total != null && t.dd_room_total <= 0 ? "dn" : "",
        to.dd_floor == null ? "" : `${to.dd_locked ? "travado " : "piso "}${fmt(to.dd_floor)}`)}
  </div>
  ${st.payout_caps && st.payout_caps.length ? `
    <div class="mt-caps">
      <span>Tetos de saque (Oracle 50k):</span>
      ${st.payout_caps.map((v, i) => `<b>${i + 1}º $${fmt(v, 0)}</b>`).join("")}
      <em>Notícias e fim de semana liberados · Reset 00:00 UTC</em>
    </div>` : ""}`;
}

/* Plano de lucro utilizável? (desafio de mesa não tem; plano pela metade
   cai na tela normal, com o aviso do que falta preencher) */
const mtPlano = (st) => !!(st.plan && st.plan.ok);

/* ---------- plano de lucro (goal="profit") ----------
   A mesma pergunta em quatro escalas: dia, semana, mês, alvo. Nada aqui
   reprova nada — a conta é própria; o que existe é ritmo. As DUAS leituras do
   prazo aparecem lado a lado de propósito: "Meta do dia" é o plano
   (alvo ÷ horizonte) e "Falta por dia" é a realidade (o que sobra ÷ os dias
   que sobram). Mostrar só uma esconde metade da conversa. */
/* Tile de um período (semana/mês). A meta é a cota REAL daquele período no
   plano — a mesma que a tabela lá embaixo mostra. Usar aqui a média do plano
   (52/12 semanas) e ali a cota do mês fazia a tela dar dois números para a
   mesma coisa: 43.333 em cima, 42.000 embaixo. A média só entra quando o
   período ainda não existe (nenhum dia decorrido). */
function mtPer(lab, per, padrao) {
  const alvo = per ? per.target : padrao;
  const pct = alvo > 0 && per ? ` · ${Math.round((per.net / alvo) * 100)}% da meta` : "";
  return mtCel(lab, per ? signed(per.net) : "—", per ? clsPnl(per.net) : "",
               `de ${fmt(alvo, 0)}${pct}${per && per.partial ? " · em curso" : ""}`);
}

function mtTodayPlano(st) {
  const p = st.plan, to = st.totals;
  const dt = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
  /* a projeção pode cair anos à frente (ritmo real baixinho) e "21/04" sem o
     ano lia como abril que vem — o ano só aparece quando difere do alvo */
  const dtAno = (iso) => dt(iso) + (iso.slice(0, 4) === p.end.slice(0, 4) ? "" : `/${iso.slice(2, 4)}`);
  const ritmo = p.pace_mode === "compound"
    ? `${fmt(p.rate_pct, 2)}% ao dia` : "dinheiro fixo";
  const per = (v, alvo) => (alvo > 0 ? `${Math.round((v / alvo) * 100)}% da meta` : "");

  return `<div class="mt-today">
    ${mtCel("Hoje", signed(to.today), clsPnl(to.today),
        to.floating ? `flutuante ${signed(to.floating)}` : "fechado")}
    ${mtCel("Meta do dia", fmt(p.day_target), "", ritmo)}
    ${mtCel("Falta por dia", fmt(p.needed_per_day),
        p.needed_per_day > p.day_target ? "warn" : "up",
        `pra chegar em ${dt(p.end)}`)}
    ${mtPer("Semana", p.week, p.week_target)}
    ${mtPer("Mês", p.month, p.month_target)}
    ${mtCel("Ritmo", signed(p.ahead), p.ahead >= 0 ? "up" : "warn",
        p.ahead >= 0
          ? `adiantado ${p.ahead_days == null ? "" : `≈${fmt(Math.abs(p.ahead_days), 1)}d`}`
          : `atrasado ${p.ahead_days == null ? "" : `≈${fmt(Math.abs(p.ahead_days), 1)}d`}`)}
    ${mtCel("Falta pro alvo", fmt(p.remaining), p.remaining <= 0 ? "up" : "",
        `de ${fmt(p.target_profit, 0)} · ${p.days_left} dia(s)`)}
    ${mtCel("Chegada projetada", p.eta_date ? dtAno(p.eta_date) : "—",
        p.eta_date && p.eta_date > p.end ? "warn" : "up",
        p.eta_date && p.eta_date > p.end ? `depois do alvo (${dt(p.end)})` : "pelo ritmo real")}
  </div>`;
}

/* O calendário: uma célula por pregão do horizonte, agrupada por mês. É a
   tela que o plano pede — "quanto eu tenho que fazer, e em que dias" só vira
   concreto quando os dias estão desenhados. Segunda a sexta em 5 colunas: no
   celular, 7 colunas com dois espaços mortos desperdiçam 28% da largura. */
function mtCalendario(st) {
  const p = st.plan;
  const hoje = new Date();
  const hojeIso = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, "0")}-${String(hoje.getDate()).padStart(2, "0")}`;
  const MES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
               "agosto", "setembro", "outubro", "novembro", "dezembro"];

  const meses = new Map();
  for (const c of p.calendar) {
    const k = c.date.slice(0, 7);
    if (!meses.has(k)) meses.set(k, []);
    meses.get(k).push(c);
  }

  const bloco = ([k, dias]) => {
    const [ano, mes] = k.split("-").map(Number);
    /* new Date("2026-08-03") é meia-noite UTC e, em UTC−4, cai no dia 2 —
       o mês inteiro andava uma coluna. Construir por partes é local. */
    const col = (iso) => {
      const [a, m, d] = iso.split("-").map(Number);
      return new Date(a, m - 1, d).getDay();          // 1=segunda … 5=sexta
    };
    const vazias = Array(Math.max(0, col(dias[0].date) - 1)).fill(
      `<i class="mt-cal-d vazio"></i>`).join("");
    const cels = dias.map((c) => {
      const cl = c.future ? "fut"
        : !c.traded ? "vazio-dia"
        : c.net < 0 ? "dn" : c.ok ? "ok" : "miss";
      const val = c.future ? fmt(c.target, 0)
        : !c.traded ? "—" : signed(c.net, 0);
      return `<i class="mt-cal-d ${cl} ${c.date === hojeIso ? "hoje" : ""}"
        title="${c.date} · meta ${fmt(c.target)}${c.traded ? ` · líquido ${signed(c.net)}` : ""}">
        <b>${Number(c.date.slice(8, 10))}</b><span>${val}</span></i>`;
    }).join("");
    return `<div class="mt-cal-m">
      <div class="mt-cal-h">${MES[mes - 1]} ${ano}</div>
      <div class="mt-cal-g">
        ${["seg", "ter", "qua", "qui", "sex"].map((d) => `<em class="mt-cal-dow">${d}</em>`).join("")}
        ${vazias}${cels}
      </div>
    </div>`;
  };

  return `<div class="mt-cal">${[...meses].map(bloco).join("")}</div>
    <div class="mt-cal-leg">
      <span><i class="ok"></i> bateu a meta do dia</span>
      <span><i class="miss"></i> positivo, abaixo da meta</span>
      <span><i class="dn"></i> negativo</span>
      <span><i class="fut"></i> ainda por vir (mostra a meta)</span>
    </div>`;
}

/* Semanas e meses fechados: a mesma cota da curva do plano, agregada. É onde
   se vê que "faltou pouco todo dia" vira um mês inteiro atrás. */
function mtPeriodos(st) {
  const p = st.plan;
  const dt = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
  /* Período em curso é cobrado só pelo que já passou dele — a semana de
     segunda-feira não nasce reprovada por não ter os cinco dias ainda. A
     coluna "meta" mostra sempre a cota INTEIRA, que é o que se persegue. */
  const linha = (nome, x) => `
    <tr>
      <td class="nm">${nome}</td>
      <td class="${clsPnl(x.net)}">${signed(x.net)}</td>
      <td class="dim">${fmt(x.target, 0)}</td>
      <td>${x.partial
        ? `<span class="mt-pill ${x.ok ? "up" : ""}" title="parcial: até hoje a cota é ${fmt(x.target_to_date, 0)}">em curso${x.ok ? " · no ritmo" : ""}</span>`
        : x.ok ? `<span class="mt-pill up">bateu</span>`
        : `<span class="mt-pill">${fmt(x.target - x.net, 0)} a menos</span>`}</td>
    </tr>`;
  const semanas = (p.weeks || []).slice().reverse()
    .map((w) => linha(`${dt(w.start)}–${dt(w.end)}`, w)).join("");
  const meses = (p.months || []).slice().reverse()
    .map((m) => linha(m.key, m)).join("");
  const tabela = (titulo, corpo) => !corpo ? "" : `
    <div class="rp-tbl">
      <table>
        <thead><tr><th>${titulo}</th><th>líquido</th><th>meta</th><th></th></tr></thead>
        <tbody>${corpo}</tbody>
      </table>
    </div>`;
  return tabela("semana", semanas) + tabela("mês", meses);
}

/* ---------- checklist ---------- */
/* dinheiro tem centavos; contagem de dias não; percentual leva o símbolo.
   O backend manda `unit` justamente para a tela não ter que adivinhar. */
function mtVal(v, unit) {
  if (v == null) return "—";
  if (unit === "count") return String(Math.round(v));
  if (unit === "pct") return fmt(v, 1) + "%";
  return fmt(v);
}

/* miolo do anel em %. Acima de 999 o número encosta no traço do anel (é raro,
   mas acontece: drawdown estourado dá 1606%), então só esse caso encolhe. */
function ringPct(pct) {
  const n = Math.round(pct);
  return (n >= 1000 ? `<span class="ring-sm">${n}</span>` : n) + "<i>%</i>";
}

/* Cada regra vira um medidor. O anel dá a leitura de relance ("estou perto?")
   e o número embaixo dá a exata — a cor nunca carrega informação sozinha.

   Dois sentidos, e eles são opostos:
     progresso — encher é BOM (lucro, dias válidos)
     consumo   — encher é RUIM: é quanto da folga já foi gasta (drawdown,
                 consistência, prazo). Cheio = estourou.
   Por isso o backend manda `kind` junto da fração: adivinhar pelo id aqui
   quebraria na primeira regra nova. */
function mtGauge(c) {
  const tone = c.tone || (c.ok ? "up" : "dn");
  const anel = c.frac == null
    ? ringArc(c.ok ? 1 : 0, tone, c.ok ? "✓" : "—")
    : c.slots
      /* contagem: fatias contáveis, não um arco de 40% */
      ? ringSegments(Math.round(c.frac * c.slots), c.slots, tone)
      /* O ARCO sempre usa a fração com teto — não dá pra desenhar mais que a
         volta inteira, e é ele que grita quando a regra estoura.
         O NÚMERO do miolo é o da PRÓPRIA regra:
         - regra medida em % (consistência): o percentual dela, 37,8% — o
           mesmo que a linha de baixo escreve. Mostrar ali o consumo do limite
           (189%) era percentual de percentual, e lia como contradição em cima
           de um valor dizendo "37,8% de 20,0%";
         - regra em dinheiro: o consumo do limite sem teto (414,23 de 1.000 =
           41%), que é a única leitura natural — e sem teto porque uma trava
           estourada em 189% escrita como "100%" subestima a quebra. */
      : ringArc(c.frac, tone,
                ringPct(c.unit === "pct" ? c.current : (c.frac_raw ?? c.frac) * 100));

  /* "X de Y" em todo medidor: o rótulo já diz se Y é alvo ou teto
     ("Alvo de lucro (8%)" vs "Perda máx. do dia (4%)"), então repetir a
     palavra aqui só somava ruído. */
  const alvo = c.need != null ? `<em>de ${mtVal(c.need, c.unit)}</em>` : "";

  return `<div class="mt-g ${c.ok ? "ok" : "off"}" title="${c.label}">
    ${anel}
    <div class="mt-g-txt">
      <span class="mt-g-lab">${c.ok ? "✓" : "○"} ${c.label}</span>
      <span class="mt-g-val ${tone}">${mtVal(c.current, c.unit)} ${alvo}</span>
      ${c.note ? `<span class="mt-g-note">${c.note}</span>` : ""}
    </div>
  </div>`;
}

function mtChecks(st) {
  if (!st.checks.length) {
    return `<div class="empty">Nenhuma regra configurada — edite o desafio.</div>`;
  }
  /* as travas de perda vêm depois das metas: são restrição, não objetivo */
  const TRAVAS = ["max_daily_loss", "max_total_loss", "max_trade_loss"];
  const ordem = (c) => (c.id === "config" ? 0 : TRAVAS.includes(c.id) ? 2 : 1);
  const cs = st.checks.slice().sort((a, b) => ordem(a) - ordem(b));
  return `<div class="mt-gauges">${cs.map(mtGauge).join("")}</div>`;
}

/* ---------- projeção ---------- */
function mtProjection(st) {
  const t = st.targets;
  /* Dia que existe no histórico e não entrou na conta por ser anterior ao
     início do desafio. Antes isso sumia calado — e um dia válido a menos sem
     explicação parece bug do app, não configuração. */
  const fora = st.excluded_before;
  if (fora) {
    return `<div class="mt-banner warn">
      <b>${fora.days} dia(s) do histórico estão fora da conta</b> por serem
      anteriores ao início do desafio (${fora.date.slice(8, 10)}/${fora.date.slice(5, 7)}).
      São ${signed(fora.net)} desde ${fora.first.slice(8, 10)}/${fora.first.slice(5, 7)}.
      Se o desafio começou antes disso, corrija a data de início — ou deixe-a
      vazia para contar o histórico inteiro.</div>` + mtProjection2(st);
  }
  return mtProjection2(st);
}

function mtProjection2(st) {
  const t = st.targets;
  const cfg = st.checks.find((c) => c.id === "config");
  if (cfg) {
    return `<div class="mt-banner warn">
      <b>O saldo inicial do desafio não bate com a conta.</b>
      Você configurou ${fmt(cfg.current)} e a conta sugere ${fmt(cfg.need)}.
      Enquanto isso não fechar, as réguas saem em dinheiro errado e o drawdown
      acusa quebra que não existe — corrija o saldo inicial ou a conta ligada
      ao desafio.</div>`;
  }
  if (t.days_left == null) {
    return `<div class="mt-banner dim">Defina uma <b>meta por dia</b> no desafio
      para o app projetar quantos dias faltam.</div>`;
  }
  if (t.days_left === 0) {
    return `<div class="mt-banner up">✓ Regras cumpridas. Feche as posições e
      solicite o saque — confira no painel da mesa antes.</div>`;
  }
  const falta = st.checks.filter((c) => !c.ok && c.id !== "max_total_loss" && c.id !== "max_daily_loss");
  /* Dia válido NÃO precisa ser consecutivo — a mesa conta quantos bateram a
     régua, não se vieram em sequência. Então a data sai do ritmo real, e a
     tela diz qual ritmo é esse em vez de esconder a premissa. */
  const ritmo = t.pace == null ? ""
    : ` (no seu ritmo de ${fmt(t.pace * 5, 1)} dia(s) válido(s) por semana de pregão)`;
  return `<div class="mt-banner">
    Faltam <b>${t.days_left} dia(s) válido(s)</b> de ${fmt(t.day_target)}${
      t.eta_date ? ` — projeção ${t.eta_date.slice(8, 10)}/${t.eta_date.slice(5, 7)}${ritmo}` : ""}.
    ${t.pace == null && t.eta_date ? " A projeção assume um dia válido por pregão até haver histórico." : ""}
    ${falta.length ? `Pendente: ${falta.map((c) => c.label.toLowerCase()).join(" · ")}.` : ""}
  </div>`;
}

/* ---------- tabela de dias ---------- */
function mtDays(st) {
  if (!st.days.length) return `<div class="empty">Nenhum dia no período do desafio.</div>`;
  const bars = barChart(st.days.map((d) => ({
    label: d.date.slice(8, 10) + "/" + d.date.slice(5, 7),
    value: d.net,
    hint: `${d.date} · ${signed(d.net)}${d.valid ? " · dia válido" : ""}`,
  })), { H: 120, w: (($("mt-body") || {}).clientWidth) || 0 });

  /* Ordem pensada para o celular: a tabela é mais larga que a tela e rola.
     "conta?" vem logo depois do resultado porque é a régua do desafio — deixá-la
     por último a escondia atrás da rolagem, que é o pior lugar para a única
     coluna que diz se o dia serviu para alguma coisa. Acumulado e % do total
     são derivados: podem rolar. */
  const linhas = st.days.slice().reverse().map((d) => `
    <tr>
      <td class="nm">${d.date.slice(8, 10)}/${d.date.slice(5, 7)}${
        d.manual ? ` <em class="mt-man">manual</em>` : ""}</td>
      <td class="${clsPnl(d.net)}">${signed(d.net)}</td>
      <td>${d.valid ? `<span class="mt-pill up">válido</span>`
        : d.net < 0 ? `<span class="mt-pill dn">negativo</span>`
        /* o motivo no title: "não conta" sozinho deixa você adivinhar entre
           faltou lucro, foi negativo, e a régua nem existe */
        : `<span class="mt-pill" title="${d.why || ""}">não conta</span>`}</td>
      <td class="dim">${signed(d.cum)}</td>
      <td class="dim">${d.share_pct == null ? "—" : fmt(d.share_pct, 1) + "%"}</td>
    </tr>`).join("");

  /* Os dias que não contaram, com o porquê em texto. No celular o `title`
     do selo não aparece (não há hover), e é justamente onde a dúvida bate. */
  const fora = st.days.filter((d) => !d.valid && d.why).slice(-4).reverse();
  const porques = fora.length ? `<div class="mt-why">${fora.map((d) =>
    `<span><b>${d.date.slice(8, 10)}/${d.date.slice(5, 7)}</b> ${d.why}</span>`
  ).join("")}</div>` : "";

  return `<div class="rp-scroll">${bars}</div>
    ${porques}
    <div class="rp-tbl">
      <table>
        <thead><tr><th>dia</th><th>líquido</th><th>conta?</th>
          <th>acum.</th><th>% do total</th></tr></thead>
        <tbody>${linhas}</tbody>
      </table>
    </div>`;
}

/* De qual conta saem os números deste desafio — dito só quando NÃO é o
   óbvio. Amarrado à conta que está na tela: nada a dizer. Sem amarra com
   várias contas: ele troca de conta junto com o seletor, o que é ótimo pra
   quem tem uma conta só e armadilha pra quem tem duas mesas. Amarrado a uma
   conta que sumiu: os números são de outra conta, e isso é grave. */
function mtVinculo(s) {
  if (s.account_missing) {
    return ` · <span class="mt-c-acc dn" title="amarrado à conta '${s.account_missing}', que não está no accounts.json — os números abaixo são da conta ${s.account_label}">conta sumiu</span>`;
  }
  if (!s.account_bound && mtContasTotal > 1) {
    return ` · <span class="mt-c-acc" title="sem conta amarrada: acompanha a conta escolhida no topo (agora, ${s.account_label})">segue a conta ativa</span>`;
  }
  return "";
}

/* ---------- lista de desafios ---------- */
function mtList() {
  /* com várias contas, "nenhum desafio" precisa dizer DE QUAL conta se está
     falando: a Metas mostra os desafios da conta selecionada no topo, e um
     desafio da outra mesa não sumiu — está na conta dele */
  const daConta = mtContasTotal > 1 && mtConta ? ` para <b>${mtConta}</b>` : "";
  if (!mtStates.length) {
    return `<div class="empty">Nenhum desafio cadastrado${daConta}.<br>
      <span class="rp-note">Cadastre a mesa que você opera e o app passa a dizer
      a meta, o teto e o stop de cada dia.</span></div>`;
  }
  return `<div class="mt-cards">` + mtStates.map((s) => {
    const [cl, txt0] = MT_STATUS[s.status] || ["", s.status];
    /* "saque liberado" é vocabulário de mesa: na conta própria o que existe é
       o alvo, e ninguém libera nada */
    const txt = s.goal === "profit" && s.status === "liberado" ? "alvo batido" : txt0;
    const pct = s.progress == null ? 0 : Math.round(s.progress * 100);
    return `<button type="button" class="mt-card ${s.id === mtSel ? "on" : ""}"
        data-id="${s.id}">
      <span class="mt-c-top">
        <b>${s.label}</b>
        <span class="mt-pill ${cl}">${txt}</span>
      </span>
      <span class="mt-c-sub">${mtPlano(s)
        ? `alvo ${fmt(s.plan.target_profit, 0)} até ${s.plan.end.slice(8, 10)}/${s.plan.end.slice(5, 7)}`
        : `${s.firm || "—"} · ${fmt(s.start_balance, 0)}`}${mtVinculo(s)}</span>
      <span class="mt-bar"><i class="${cl}" style="width:${pct}%"></i></span>
      <span class="mt-c-foot">
        <em>${s.checks_done}/${s.checks_total} ${s.goal === "profit" ? "metas" : "regras"}</em>
        <em class="${clsPnl(s.totals.profit)}">${signed(s.totals.profit)}</em>
        <em>${s.targets.days_left == null ? "—" : `${s.targets.days_left}d`}</em>
      </span>
    </button>`;
  }).join("") + `</div>`;
}

/* ---------- formulário ---------- */
const MT_CAMPOS = [
  ["profit_target_pct", "Alvo de lucro %", "vazio = não tem (ciclo de saque)"],
  ["min_total_profit_pct", "Lucro mínimo %", "do saldo inicial"],
  ["min_trading_days", "Dias válidos", "quantidade mínima"],
  ["min_day_profit_pct", "Mín. por dia %", "o que faz o dia contar"],
  ["consistency_max_day_pct", "Consistência %", "melhor dia abaixo de X% do total"],
  ["max_daily_loss_pct", "Perda máx. dia %", ""],
  ["max_total_loss_pct", "Perda máx. total %", ""],
  ["max_trade_loss_pct", "Perda máx. trade %", "por posição; costuma ser quebra dura"],
  ["deadline_days", "Prazo (dias)", "vazio = sem prazo"],
];

/* O plano da conta própria. Só aparece no objetivo "Meta de lucro": numa mesa
   estes campos não querem dizer nada, e formulário longo é formulário que
   ninguém preenche até o fim. */
function mtFormPlano(f) {
  const t = f.target || {};
  const v = (x) => (x == null || x === "" ? "" : x);
  const op = (val, atual, txt) => `<option value="${val}" ${val === atual ? "selected" : ""}>${txt}</option>`;
  return `<h4 class="mt-f-h">Plano de lucro</h4>
    <div class="mt-grid">
      <label class="mt-f"><span>Alvo</span>
        <input type="number" step="any" data-t="amount" value="${v(t.amount)}">
        <em>o número que você quer alcançar</em></label>
      <label class="mt-f"><span>O alvo é</span>
        <select data-t="basis">
          ${op("profit", t.basis, "lucro acumulado")}
          ${op("balance", t.basis, "saldo final da conta")}
        </select>
        <em>saldo final desconta o que a conta já tem</em></label>
      <label class="mt-f"><span>Horizonte (meses)</span>
        <input type="number" step="1" data-t="months" value="${v(t.months)}">
        <em>o "2 meses no mínimo"; a data-alvo abaixo tem prioridade</em></label>
      <label class="mt-f"><span>Data-alvo</span>
        <input type="date" data-t="end_date" value="${v(t.end_date)}">
        <em>vazia = sai dos meses</em></label>
      <label class="mt-f"><span>Dias por semana</span>
        <input type="number" step="1" min="1" max="5" data-t="days_per_week" value="${v(t.days_per_week)}"></label>
      <label class="mt-f"><span>Ritmo</span>
        <select data-t="pace_mode">
          ${op("linear", t.pace_mode, "dinheiro fixo por dia")}
          ${op("compound", t.pace_mode, "% do saldo (composto)")}
        </select>
        <em>composto: a meta cresce junto com a conta</em></label>
    </div>`;
}

function mtFormHtml() {
  const f = mtForm;
  const num = (v) => (v == null || v === "" ? "" : v);
  const campos = MT_CAMPOS.map(([k, lab, hint]) => `
    <label class="mt-f">
      <span>${lab}</span>
      <input type="number" step="any" data-r="${k}" value="${num(f.rules[k])}">
      ${hint ? `<em>${hint}</em>` : ""}
    </label>`).join("");

  const contas = accounts.map((a) =>
    `<option value="${a.id}" ${a.id === f.account_id ? "selected" : ""}>${a.label}</option>`).join("");

  return `<div class="mt-form">
    <div class="mt-f-head">
      <h3>${f._novo ? "Novo desafio" : "Editar desafio"}</h3>
      <button type="button" class="mini" id="mt-cancel">✕</button>
    </div>

    ${f._novo ? `<label class="mt-f wide">
      <span>Preset</span>
      <select id="mt-preset">
        <option value="">— escolher —</option>
        ${mtPresets.map((p) => `<option value="${p.preset_id}">${p.preset_label}</option>`).join("")}
      </select>
      <em id="mt-preset-note">${f._nota || "preenche os campos; tudo continua editável"}</em>
    </label>` : ""}

    <div class="mt-grid">
      <label class="mt-f"><span>Nome</span><input type="text" data-f="label" value="${f.label}"></label>
      <label class="mt-f"><span>Mesa</span><input type="text" data-f="firm" value="${f.firm}"></label>
      <label class="mt-f"><span>Saldo inicial</span>
        <input type="number" step="any" data-f="start_balance" value="${f.start_balance}"></label>
      <label class="mt-f"><span>Início</span>
        <input type="date" data-f="start_date" value="${f.start_date}">
        <em>vazio = desde o começo do histórico</em></label>
      <label class="mt-f"><span>Conta MT5</span>
        <select data-f="account_id"><option value="">— a conta ativa —</option>${contas}</select>
        ${mtContasTotal > 1 ? `<em>com mais de uma conta, amarre: sem amarra o
          desafio muda de conta junto com o seletor do topo</em>` : ""}</label>
      <label class="mt-f"><span>Objetivo</span>
        <select data-f="goal" id="mt-goal">
          <option value="payout" ${f.goal === "payout" ? "selected" : ""}>Liberar saque (mesa)</option>
          <option value="challenge" ${f.goal === "challenge" ? "selected" : ""}>Passar de fase (mesa)</option>
          <option value="profit" ${f.goal === "profit" ? "selected" : ""}>Meta de lucro (corretora)</option>
        </select></label>
      <label class="mt-f"><span>Fuso do dia</span>
        <input type="number" step="1" data-f="tz_offset_h" value="${f.tz_offset_h}">
        <em>horas; 0 = como o MT5 mostra</em></label>
      <label class="mt-f"><span>Base do drawdown</span>
        <select data-r="drawdown_basis">
          <option value="static" ${f.rules.drawdown_basis === "static" ? "selected" : ""}>Estático (saldo inicial)</option>
          <option value="trailing" ${f.rules.drawdown_basis === "trailing" ? "selected" : ""}>Trailing (pico de equity)</option>
          <option value="eod_trailing" ${f.rules.drawdown_basis === "eod_trailing" ? "selected" : ""}>Trailing no fim do dia</option>
        </select></label>
    </div>

    ${f.goal === "profit" ? mtFormPlano(f) : ""}

    <h4 class="mt-f-h">${f.goal === "profit" ? "Travas (opcionais)" : "Regras da mesa"}</h4>
    <div class="mt-grid">${campos}</div>

    <h4 class="mt-f-h">Meu plano</h4>
    <div class="mt-grid">
      <label class="mt-f"><span>Meta por dia</span>
        <input type="number" step="any" data-p="daily_target" value="${f.plan.daily_target}">
        <em>em dinheiro; é a base da projeção</em></label>
      <label class="mt-f"><span>RR</span>
        <input type="number" step="any" data-p="rr" value="${f.plan.rr}"></label>
    </div>

    <p class="rp-note">Regra de mesa muda sem aviso — o preset é ponto de partida,
      não promessa. <b>Confira no painel da mesa antes de solicitar saque.</b></p>

    <div class="mt-f-acts">
      <button type="button" id="mt-save" class="mt-primary">Salvar</button>
      ${f._novo ? "" : `<button type="button" id="mt-del" class="ghost">Apagar</button>`}
    </div>
  </div>`;
}

function mtNovo() {
  mtForm = {
    _novo: true, id: "d" + Date.now().toString(36),
    label: "Novo desafio", firm: "", account_id: accId || "",
    goal: "payout", start_balance: 10000,
    /* VAZIO, não hoje. Cadastrar um desafio que já está em andamento é o
       caso normal, e "hoje" descartava em silêncio todos os dias anteriores —
       inclusive dias válidos já conquistados. Vazio = conta o histórico
       inteiro; quem quiser cortar põe a data. */
    start_date: "", tz_offset_h: 0,
    rules: { drawdown_basis: "static" }, plan: { daily_target: 0, rr: 2 },
    target: { amount: null, basis: "profit", months: null, end_date: "",
              days_per_week: 5, pace_mode: "linear" },
    manual_days: [],
  };
  mtPresetsLoad().then(mtRender);
  mtRender();
}

function mtEditar(id) {
  const ch = mtChallenges.find((c) => c.id === id);
  if (!ch) return;
  mtForm = JSON.parse(JSON.stringify(ch));
  mtForm._novo = false;
  mtRender();
}

function mtColeta() {
  const f = mtForm;
  document.querySelectorAll("#mt-body [data-f]").forEach((el) => {
    const k = el.dataset.f;
    f[k] = el.type === "number" ? (el.value === "" ? 0 : parseFloat(el.value)) : el.value;
  });
  document.querySelectorAll("#mt-body [data-r]").forEach((el) => {
    /* campo vazio vira null, não zero: "sem regra de consistência" e
       "consistência de 0%" são coisas MUITO diferentes */
    f.rules[el.dataset.r] = el.type === "number"
      ? (el.value === "" ? null : parseFloat(el.value)) : el.value;
  });
  document.querySelectorAll("#mt-body [data-p]").forEach((el) => {
    f.plan[el.dataset.p] = el.value === "" ? 0 : parseFloat(el.value);
  });
  f.target = f.target || {};
  document.querySelectorAll("#mt-body [data-t]").forEach((el) => {
    /* vazio vira null (e não 0): "sem horizonte" e "horizonte de 0 meses" são
       coisas diferentes, e o backend precisa distinguir pra saber o que pedir */
    f.target[el.dataset.t] = el.type === "number"
      ? (el.value === "" ? null : parseFloat(el.value)) : el.value;
  });
  const { _novo, _nota, ...limpo } = f;
  return limpo;
}

/* ---------- render ---------- */
function mtRender() {
  const root = $("mt-body");
  if (!root) return;

  if (mtForm) { root.innerHTML = mtFormHtml(); mtLigaForm(); return; }
  if (mtErr) { root.innerHTML = `<div class="empty">${mtErr}</div>`; return; }
  if (mtLoading && !mtStates.length) { root.innerHTML = `<div class="empty">Carregando…</div>`; return; }

  const st = mtStates.find((s) => s.id === mtSel);
  root.innerHTML = mtList() + (st ? `
    ${st.account_missing ? `<div class="rp-warn">
      <b>Este desafio está amarrado à conta <code>${st.account_missing}</code>, que
      não existe mais</b> (renomeada ou removida do <code>accounts.json</code>).
      Os números abaixo são da conta <b>${st.account_label}</b>, não dela —
      abra <em>Editar desafio</em> e escolha a conta certa.</div>` : ""}
    ${st.history_ok ? "" : `<div class="rp-warn dim">Sem histórico de trades ainda —
      só os dias lançados à mão entram na conta. O serviço <b>AccountExport</b>
      precisa estar rodando com a versão que escreve <code>history_state.json</code>.</div>`}
    ${st.reconcile && st.reconcile.ok === false ? `<div class="rp-warn">
      <b>Os números não fecham com o saldo</b> (diferença de ${signed(st.reconcile.diff)}).
      Tem lançamento que o app não está lendo, então o lucro abaixo está incompleto.
      </div>` : ""}
    ${st.plan && !st.plan.ok ? `<div class="rp-warn">
      <b>O plano de lucro está incompleto:</b> ${st.plan.why}.
      Abra <em>Editar desafio</em> — sem isso não há meta do dia para calcular.
      </div>` : ""}
    <h3 class="rp-h">Hoje</h3>
    <div class="rp-block">${mtPlano(st) ? mtTodayPlano(st) : mtToday(st) + mtProjection(st)}</div>
    <h3 class="rp-h">${mtPlano(st) ? "Metas" : "Regras"}</h3>
    <div class="rp-block">${mtChecks(st)}</div>
    ${mtPlano(st) ? `
      <h3 class="rp-h">Calendário</h3>
      <div class="rp-block">${mtCalendario(st)}</div>
      <h3 class="rp-h">Semanas e meses</h3>
      <div class="rp-block">${mtPeriodos(st)}</div>`
    : `
      <h3 class="rp-h">Dias do desafio</h3>
      <div class="rp-block">${mtDays(st)}</div>`}
    <div class="mt-acts">
      <button type="button" id="mt-edit" class="ghost">Editar desafio</button>
    </div>` : "");

  root.querySelectorAll(".mt-card").forEach((b) => {
    b.onclick = () => {
      mtSel = b.dataset.id;
      localStorage.setItem(mtSelKey(), mtSel);
      mtRender();
    };
  });
  const ed = $("mt-edit");
  if (ed) ed.onclick = () => mtEditar(mtSel);
}

function mtLigaForm() {
  $("mt-cancel").onclick = () => { mtForm = null; mtRender(); };
  /* trocar o objetivo mostra/esconde o bloco do plano — sem re-render o
     usuário escolhe "meta de lucro" e não aparece campo nenhum pra preencher */
  const g = $("mt-goal");
  if (g) g.onchange = () => { mtForm = mtColeta(); mtRender(); };
  $("mt-save").onclick = () => mtSave(mtColeta());
  const del = $("mt-del");
  if (del) del.onclick = () => mtDelete(mtForm.id);

  const sel = $("mt-preset");
  if (sel) {
    sel.onchange = () => {
      const p = mtPresets.find((x) => x.preset_id === sel.value);
      if (!p) return;
      /* preset preenche, não tranca: o id e a conta escolhida ficam */
      const { preset_id, preset_label, preset_note, ...campos } = p;
      mtForm = { ...mtForm, ...JSON.parse(JSON.stringify(campos)), _nota: preset_note };
      mtRender();
    };
  }
}

/* ---------- registro ---------- */
PAGES.metas = {
  label: "Metas",
  icon: svgIcon(`<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.4"/>
    <path d="M12 4v3M12 17v3M4 12h3M17 12h3"/>`),
  live: false,

  mount() { $("mt-new").onclick = () => mtNovo(); },

  /* Troca de conta: a lista, a seleção e o formulário são todos da conta
     velha. `mtSel` volta a "" pra ser relido da chave da conta nova, e o
     formulário aberto fecha — salvar ali gravaria o desafio de uma conta com
     a tela mostrando outra. Quem recarrega é o `enter()`, que o `core.js`
     chama de novo na troca. */
  reset() {
    mtStates = []; mtChallenges = []; mtAt = 0;
    mtSel = ""; mtForm = null; mtConta = ""; mtErr = "";
  },

  enter() { mtLoad(); },

  update() {},
};
