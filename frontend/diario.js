/* diario.js — página Diário (fase E).

   Reports diz o QUE aconteceu; aqui fica o POR QUÊ. O que faz a página valer
   a pena não é a nota em si, é o cruzamento: o bloco "por etiqueta" soma o
   resultado dos dias marcados, e aí dá para ver quanto custa operar apressado
   em vez de só lembrar que custa.

   As duas escalas são diferentes de propósito: humor é contexto, disciplina é
   se eu segui o plano. Dia lucrativo com disciplina 2 é um dia ruim que deu
   certo — e é justamente esse que engana no Reports. */
"use strict";

let djData = null;
let djRange = localStorage.getItem("dj_range") || "90d";
let djLoading = false;
let djErr = "";
let djEdit = null;          /* data em edição, ou null */
const DJ_TTL_MS = 30000;
let djAt = 0;

const DJ_RANGES = [["30d", "30d"], ["90d", "90d"], ["365d", "1a"], ["all", "tudo"]];
const DJ_ESCALAS = [["mood", "Humor"], ["discipline", "Disciplina"]];

/* ---------- busca ---------- */
async function djLoad(force = false) {
  if (djLoading) return;
  if (!force && djData && Date.now() - djAt < DJ_TTL_MS) return;
  djLoading = true; djErr = "";
  djRender();
  try {
    djData = await api(`/api/journal?range=${encodeURIComponent(djRange)}`);
    djAt = Date.now();
  } catch (e) {
    djErr = "Não deu para carregar o diário.";
  }
  djLoading = false;
  djRender();
}

function djSetRange(v) {
  if (v === djRange) return;
  djRange = v;
  localStorage.setItem("dj_range", v);
  djData = null;
  djLoad(true);
}

async function djSave(data, entry) {
  try {
    await api("/api/journal", { kind: "days", key: data, entry });
    djEdit = null;
    await djLoad(true);
  } catch (e) {
    djErr = "Não deu para salvar a nota.";
    djRender();
  }
}

/* ---------- blocos ---------- */
const djDia = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

function djTags(tags) {
  if (!tags || !tags.length) return "";
  return `<span class="dj-tags">${tags.map((t) =>
    `<em class="dj-tag">${t}</em>`).join("")}</span>`;
}

function djEscala(n) {
  if (n == null) return "";
  return `<span class="dj-esc">${"●".repeat(n)}<i>${"●".repeat(5 - n)}</i></span>`;
}

function djTagBlock(tags) {
  if (!tags || !tags.length) {
    return `<div class="empty">Marque os dias com etiquetas e o app soma o
      resultado de cada uma aqui.</div>`;
  }
  return hbars(tags.map((t) => ({
    label: t.tag, value: t.net,
    text: `${signed(t.net)} · ${t.days}d · média ${signed(t.avg)}`,
  }))) + `<p class="rp-note">Dia com duas etiquetas conta nas duas — a pergunta é
    "quanto rendem os dias com esta marca", não uma partilha do lucro.</p>`;
}

function djEditor(linha) {
  const n = linha.note || { text: "", tags: [], mood: null, discipline: null };
  const escalas = DJ_ESCALAS.map(([k, lab]) => `
    <div class="dj-f">
      <span>${lab}</span>
      <div class="dj-stars" data-esc="${k}">
        ${[1, 2, 3, 4, 5].map((i) =>
          `<button type="button" class="${n[k] >= i ? "on" : ""}" data-v="${i}">●</button>`).join("")}
        <button type="button" class="dj-clear" data-v="">limpar</button>
      </div>
    </div>`).join("");

  return `<div class="dj-editor">
    <div class="dj-e-head">
      <b>${djDia(linha.date)}</b>
      <span class="${clsPnl(linha.net)}">${signed(linha.net)}</span>
      <button type="button" class="mini" id="dj-cancel">✕</button>
    </div>
    <textarea id="dj-text" rows="4"
      placeholder="O que aconteceu? Setup, erro, o que faria diferente.">${n.text || ""}</textarea>
    <div class="dj-f">
      <span>Etiquetas</span>
      <input type="text" id="dj-tagin" value="${(n.tags || []).join(", ")}"
        placeholder="apressado, fora-do-plano, cesta-usd">
      <em>separadas por vírgula; viram minúsculas sem espaço</em>
    </div>
    ${escalas}
    <div class="dj-e-acts">
      <button type="button" id="dj-save" class="mt-primary">Salvar</button>
      ${linha.note ? `<button type="button" id="dj-del" class="ghost">Apagar nota</button>` : ""}
    </div>
  </div>`;
}

function djLinha(d) {
  const n = d.note;
  return `<div class="dj-row" data-date="${d.date}">
    <div class="dj-r-head">
      <b>${djDia(d.date)}</b>
      <span class="${clsPnl(d.net)}">${signed(d.net)}</span>
      <span class="dj-sub">${d.trades ? `${d.trades} trade(s)` : "sem trade"}</span>
      ${n ? djEscala(n.discipline) : ""}
      <button type="button" class="mini dj-ed" data-date="${d.date}">${n ? "editar" : "+ nota"}</button>
    </div>
    ${n && n.text ? `<p class="dj-text">${n.text.replace(/</g, "&lt;")}</p>` : ""}
    ${n ? djTags(n.tags) : ""}
  </div>`;
}

/* ---------- render ---------- */
function djRender() {
  const root = $("dj-body");
  if (!root) return;

  $("dj-ranges").querySelectorAll("button").forEach((b) => {
    b.classList.toggle("on", b.dataset.r === djRange);
  });

  if (djErr) { root.innerHTML = `<div class="empty">${djErr}</div>`; return; }
  if (!djData) { root.innerHTML = `<div class="empty">${djLoading ? "Carregando…" : "—"}</div>`; return; }

  const dias = djData.days || [];
  const emEdicao = djEdit && dias.find((d) => d.date === djEdit);

  root.innerHTML = `
    <h3 class="rp-h">Por etiqueta</h3>
    <div class="rp-block">${djTagBlock(djData.tags || [])}</div>
    <h3 class="rp-h">Dias</h3>
    <div class="rp-block">
      ${emEdicao ? djEditor(emEdicao) : ""}
      ${dias.length ? dias.map(djLinha).join("")
        : `<div class="empty">Nenhum dia no período.</div>`}
    </div>`;

  root.querySelectorAll(".dj-ed").forEach((b) => {
    b.onclick = () => { djEdit = b.dataset.date; djRender(); };
  });
  if (emEdicao) djLigaEditor(emEdicao);
}

function djLigaEditor(linha) {
  $("dj-cancel").onclick = () => { djEdit = null; djRender(); };

  /* as escalas são botões, não input: no celular acertar um number de 1 a 5
     com o teclado é pior que tocar na bolinha */
  document.querySelectorAll(".dj-stars").forEach((box) => {
    box.querySelectorAll("button").forEach((b) => {
      b.onclick = () => {
        const v = b.dataset.v;
        box.dataset.val = v;
        box.querySelectorAll("button[data-v]").forEach((x) => {
          if (!x.dataset.v) return;
          x.classList.toggle("on", v !== "" && +x.dataset.v <= +v);
        });
      };
    });
    if (linha.note && linha.note[box.dataset.esc] != null) {
      box.dataset.val = linha.note[box.dataset.esc];
    }
  });

  const coleta = () => {
    const esc = {};
    document.querySelectorAll(".dj-stars").forEach((box) => {
      const v = box.dataset.val;
      esc[box.dataset.esc] = v === "" || v == null ? null : +v;
    });
    return {
      text: $("dj-text").value.trim(),
      tags: $("dj-tagin").value.split(",").map((t) => t.trim()).filter(Boolean),
      ...esc,
    };
  };

  $("dj-save").onclick = () => djSave(linha.date, coleta());
  const del = $("dj-del");
  /* nota vazia é apagada pelo backend — não precisa de rota de delete */
  if (del) del.onclick = () => djSave(linha.date, { text: "", tags: [], mood: null, discipline: null });
}

/* ---------- registro ---------- */
PAGES.diario = {
  label: "Diário",
  icon: svgIcon(`<path d="M6 3h12v18l-6-4-6 4z"/><path d="M9 8h6"/>`),
  live: false,

  mount() {
    const bar = $("dj-ranges");
    bar.innerHTML = DJ_RANGES.map(([v, lab]) =>
      `<button type="button" data-r="${v}">${lab}</button>`).join("");
    bar.querySelectorAll("button").forEach((b) => {
      b.onclick = () => djSetRange(b.dataset.r);
    });
  },

  reset() { djData = null; djAt = 0; djEdit = null; },

  enter() { djLoad(); },

  update() {},
};
