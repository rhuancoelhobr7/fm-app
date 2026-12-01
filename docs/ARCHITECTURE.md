# Arquitetura & Mapa do projeto

Leia este arquivo **antes** de sair procurando código — ele diz onde está cada
coisa e onde mexer para cada tipo de tarefa, sem varrer o repo. O contrato dos
JSONs (formato exato) e as regras invioláveis estão no `CLAUDE.md`.

> **Ecossistema:** o app é multi-página desde a fase A — hoje **Trade** e
> **Análise**, **Reports**, **Metas**, **Diário** e **Config** (esta fora da
> barra, na engrenagem da topbar). O ecossistema do `ECOSSISTEMA.md` está completo.
> O projeto inteiro (contratos, motor de metas, ordem de entrega) está em
> `docs/ECOSSISTEMA.md`.

## Fluxo de dados (uma passada)

```
Indicadores MT5 (.mq5, SE_Export*)  ─escrevem─►  MQL5/Files/app_state/*.json
                                                          │ (lê, nativo no Linux)
backend/app/state_reader.py + mt5_client.py + day.py ◄────┘
        │  funde, marca staleness, monta payload
        ▼
backend/app/main.py  ── WS /ws (push on-change) + /api/* ──►  frontend/core.js
                                                                 │ render() por painel
                                                                 ▼  PWA (Tailscale HTTPS)
Execução (fase 3): live.js ─POST /api/exec/*─► exec_bridge.py ─arquivo─► OrderBridge.mq5
                    app_cmd/order_request.txt → order_result.json
```

## Onde mexer para cada tarefa

| Quero… | Mexa em |
|---|---|
| Adicionar/alterar um campo exportado | o `SE_Export*` do `.mq5` **+** o mock em `backend/mock/` **+** o contrato no `CLAUDE.md` **+** o `render*` no `frontend/live.js` |
| Mudar cadência de export | inputs `InpRefreshSec`/`InpPeriodSec` nos `.mq5`; do lado do backend, `_WS_POLL_S`/`_WS_HEARTBEAT_S` em `main.py` |
| Como o gráfico de linhas do CSS desenha | `cssChart()` em `live.js` (escala=`cssPxPerBar`, margem=`cssShiftPx`, separadores: intraday = gap + virada do dia operacional com domingo→segunda, rótulo em `dSrv`; D1/W1=mês, MN=ano via `dOp`; `cutLeadingEmpty` corta as barras sem histórico e `chartOrEmpty` troca o gráfico pela mensagem quando o TF não tem série) |
| "Quero as linhas do CSS fora do app" (estudo, impressão) | botão **⤓ exportar** no card do CSS → `backend/app/css_export.py` (`export_css()`: recorta período/TF/moeda do `css_state.json` e desenha com Pillow). A pasta nasce em `backend/exports/` e é servida em `/exports`. Escala Y por TF = "Auto" do app; `clipped`/`skipped` no `meta.json` dizem o que o TF não cobre. **Se mudar a paleta `--c-*` no CSS, mude `PALETTE` lá também** |
| Quantas barras o app mostra num TF | `InpBars` (teto) e `SE_MaxSeries` (piso real do broker) no `..._EXP.mq5`; `SE_HIST=800` é o teto do JSON. **Os dois andam juntos** (`N = min(InpBars, SE_HIST, profundidade)`): subir só um não muda nada. Comprimento oscilando? O `SE_MaxSeries` usa o **menor** histórico entre os 28 pares — o `SE_LogN` imprime no log qual par está limitando, e quem preenche a profundidade é o `SE_Preload` |
| Horários / fuso (Cuiabá) | helpers `dSrv`/`dReal`/`dOp`/`hmSrv`/`hmReal` no topo do `core.js`; `srvShift` é recalculado em `syncSrvShift()` a partir de `shiftDoEstado()`. **A fonte é `ts_srv − ts_gmt`, não o `ts`**: o `ts` (TimeCurrent) é a hora do último tick e congela com o mercado fechado, então quem contava com ele via o fuso derreter no fim de semana — domingo de manhã, ~40h de erro, e o gráfico do CSS carimbando a abertura do dia 16h adiantada. Exporter antigo (sem `ts_srv`) cai no `ts − ts_local`, e aí quem segura é a faixa `SRV_SHIFT_MIN/MAX` + o último shift bom guardado no `localStorage`. Mesma história do lado do backend em `mt5_client.server_utc_offset()` |
| Painel de conta / posições | `renderAccount()` (front); dados de `mt5_client._read_account_file()` ← `AccountExport.mq5` |
| Fechados do dia / cestas / equity | `backend/app/day.py` (`group_baskets`, `_closed_today`, `_costs_today`, `equity_sample`) + `renderDay()` |
| Diário / etiqueta de dia | `backend/app/journal.py` (`put`, `by_tag`, `merge_days`) + `frontend/diario.js`. A etiqueta é normalizada no backend (minúscula, sem espaço, acento preservado) — senão "Apressado" e "apressado " viram duas linhas na soma. `by_tag` é o que dá sentido à feature: quanto rendem os dias com cada marca |
| "Por que está DESATUALIZADO?" | `GET /api/diag` (em `main.py`) + `frontend/config.js`. Junta idade de cada estado, papéis dos terminais (`data`/`trade`), histórico e execução por conta. Antes isso exigia entrar no servidor |
| "Atualizei e o app não mudou" | cache do PWA. `core.js` chama `reg.update()` ao abrir e a cada volta pro primeiro plano, e recarrega no `controllerchange`; `sw.js` já fazia `skipWaiting`+`claim`. Config mostra o commit do backend e o cache do aparelho lado a lado — se divergirem, é cache, não deploy |
| "Meu dia não bateu com o da mesa" | fuso — e ele tem DUAS pontas. **Onde o dia corta** é o `tz` do `/api/reports` (sem `?tz=`, vem do `tz_offset_h` do desafio da conta, via `_tz_do_desafio` no `main.py`) e o `tz_offset_h` que o `_goal_state` passa ao `by_day`: os dois PRECISAM ser o mesmo, senão as duas telas somam dias diferentes do mesmo dinheiro (o total fecha e nenhuma linha bate). **Quanto o servidor está à frente do UTC** é a outra ponta: `mt5_client.server_utc_offset()` descobre quanto o servidor MT5 está à frente do UTC (exato via `ts_gmt`, estimado via `ts − mtime`); `main.py` passa **`tz_da_mesa − offset_do_servidor`** para `reports.by_day`. O `hoje` usa só `tz_da_mesa`, porque `time.time()` já é UTC. Config mostra o offset detectado |
| "Falta um dia válido na contagem" | dois filtros, e AMBOS se anunciam: `start_date` (corte por data — `goals.state` devolve `excluded_before` com quantos/quanto/desde quando) e a régua de dia válido (`why` em cada linha). O campo Início nasce vazio de propósito: preenchê-lo com hoje descartava dias já conquistados |
| "Esse trade eu nunca tive" | `worst_t` em `reports.by_day` → `_quem()` em `goals.py`. A nota do pior trade leva par, dia e a repartição bruto/custo, porque o líquido de um trade **não é** o número da coluna de lucro do MT5 (comissão e swap já entraram, regra 6): procurar aquele valor na plataforma e não achar é o esperado. Sem a repartição, número certo e bug têm a mesma cara |
| "Por que este dia não contou" | `goals.evaluate` põe `why` em cada linha de dia; `mtDays` (metas.js) lista os últimos abaixo do gráfico |
| Medidor de uma regra (anel) | `_check()` em `goals.py` calcula `frac`/`kind`/`slots`/`tone`; `ringSegments`/`ringArc` em `charts.js` desenham; `mtGauge` em `metas.js` monta o card. São **duas** frações e elas não são intercambiáveis: `frac` tem teto de 1 e é o que DESENHA o arco; `frac_raw` é o consumo real, sem teto, e é o que a tela ESCREVE no meio do anel (medidor estourado precisa dizer 189%, não 100%). `kind` decide o sentido: **progresso** (encher é bom) vs **consumo** (encher é ruim). O miolo é o número da PRÓPRIA regra: em regra medida em % (`unit: "pct"`, a consistência) ele escreve o percentual dela (37,8%), não o consumo do limite — percentual de percentual (189%) lia como contradição em cima da linha "37,8% de 20,0%". Regra nova ganha medidor sozinha se passar `frac` |
| Projeção da data de saque | `_ritmo()` + `_proximo_dia_util()` em `goals.py`. Dia válido **não precisa ser consecutivo**: a data sai do ritmo real (válidos ÷ pregões decorridos), não de pregões seguidos. `targets.pace` é o ritmo, `null` quando ainda não há histórico |
| Regra de mesa nova (campo) | `_RULES_DEFAULT` em `goals.py` + uma linha em `MT_CAMPOS` (`metas.js`) + o preset em `goals_presets.py`. O motor lê `rules` como dado: nenhum `if` por mesa |
| Preset de mesa errado / desatualizado | `goals_presets.py`. Os números da Upcomers têm teste próprio (`test_preset_oracle_bate_com_as_regras_da_mesa`) para mudá-los ser decisão, não acidente de refactor |
| "Qual desafio é de qual conta" | `_goals_da_conta` + `_goal_state` no `main.py`; front: `mtVinculo`/`mtContasTotal` no `metas.js`. A aba mostra os desafios da conta selecionada: amarrados a ela (`account_id`), sem amarra (seguem a conta ativa) e os **órfãos** — amarrados a conta que sumiu do `accounts.json`, que aparecem em todas justamente porque não teriam outra tela por onde reamarrar. Desafio sem amarra é avaliado na conta ATIVA (era na primeira configurada: com uma conta dava no mesmo, com duas media a mesa pelo histórico da corretora). Quantas contas existem vem do `accounts_total` da resposta, não do `accounts` do core — o roteador pode entrar na aba antes de o `initAccounts()` responder |
| Meta de lucro da corretora (alvo + calendário) | `plano_lucro()` no `goals.py` (bloco `target` do desafio: alvo, base, horizonte, dias/semana, ritmo) + `mtTodayPlano`/`mtCalendario`/`mtPeriodos` no `metas.js` + o preset `corretora_meta_lucro`. É o `goal: "profit"`: a mesa REPROVA, o plano só mede ritmo. A **curva planejada** é do tempo (todo pregão do horizonte) e a **meta do dia** é do dia operado — com 5 dias/semana coincidem; com 4, a meta do dia é maior. Prazo tem DUAS leituras e as duas aparecem: `day_target` (alvo ÷ horizonte, o plano) e `needed_per_day` (o que falta ÷ dias que restam, a realidade). Período fechado é cobrado pela cota inteira (`target`), o em curso só pelo que passou (`target_to_date`), senão a semana de segunda nasce reprovada |
| Página Metas / regra de mesa nova | `backend/app/goals.py` (o motor) + `goals_presets.py` (o preset) + `frontend/metas.js`. **Regra é DADO**: mesa nova é um formulário, não um patch — só mexa no código se o TIPO de regra não existir, e aí o caminho é campo em `_RULES_DEFAULT` → `_check(...)` no `evaluate` → campo em `MT_CAMPOS` no `metas.js` |
| "Quantos dias faltam" / "teto do dia" | `days_left()` e `day_cap()` no `goals.py`. Cada regra vira um piso de `k` e vale o maior. **`min_trading_days` e `1/limite` são independentes** (dão o mesmo 5 na Oracle por coincidência; mesa com 10 dias e 25% quebraria a conta antiga). O teto é o maior CENTAVO abaixo do limite aberto — teto que reprova quando se acerta não serve de alvo |
| Página Reports (KPIs, dia, cesta, par, hora, duração) | `backend/app/reports.py` (a conta toda) + `GET /api/reports` + `frontend/reports.js` (só desenha). Métrica nova = função nova no `reports.py` + um bloco no `rpRender()`. **Nada é calculado no front**: a mesma agregação alimenta o motor de Metas, e duas implementações divergiriam |
| Gráfico novo (linha, barras, heatmap) | `frontend/charts.js` — `lineChart`, `barChart`, `hbars`, `heatmap`. SVG por viewBox (estica sozinho) e **cor só por token** (`var(--up)`), que é o que faz repintar na troca de tema sem re-render |
| Bruto, custo, líquido e avulso | **A identidade é uma só no backend inteiro: `net = gross + cost + loose`** — `cost` é o custo das PERNAS (comissão+swap+taxa dos trades) e `loose` é o lançamento sem símbolo. Vale em `reports.kpis()`, `reports.by_day()` e `history.totals()`. Já quebrou uma vez: um `cost` que engolia o avulso fazia `bruto + custo` dar `net_total` enquanto o campo `net` era outro número, e dois tiles da mesma tela saíam de líquidos diferentes. `kpis()` devolve DOIS totais de propósito — `net` (só trades: é sobre ele que win rate, profit factor e expectancy fazem sentido) e `net_total` (com avulso: é o que a tela mostra grande, porque precisa bater com a soma da tabela de dias) |
| Histórico / bruto vs líquido | `backend/app/history.py` — `read_history()` é a **porta única** dos trades (nada mais abre o `history_state.json`), `build()` pareia deals por `position_id`, `totals()` soma, `reconcile()` confere a soma contra o saldo. Export: `HistoryJson`/`ExportHistory` no `AccountExport.mq5` |
| Um custo não aparece na conta | ele é deal sem símbolo e sem posição: `CostsTodayJson()` no `.mq5` (dia) e o balde `loose` do `history.py` (histórico). O filtro `kind` do `DealKind()` é quem classifica; o que ele não conhece vira `other` e **continua somando no dinheiro**, senão a conferência acusa diferença que é nossa |
| Painel MÉTRICAS-Z (IFM) | export: `SE_MetricsJson()` em `IFM_EXP.mq5` (espelha `RenderMetrics`); front: `renderMetrics()` |
| Execução de cesta / travas | `exec_bridge.py` (kill/gates/protocolo) **+** `OrderBridge.mq5` (`DoPlan`/`DoExecute`/`DoClose`) **+** UI em `live.js` (`doPlan`/`confirmExecute`/`doClose`) |
| Alvo (orçamento ATR × % dele × pips manuais) / SL e TP opcionais / Isolar pares | campos `tp_mode`/`tp_pct` (1..500%)/`tp_pips`/`sl`/`tp`/`pairs` do request: `exec_bridge.plan` (valida) → `DoPlan` no `OrderBridge.mq5` (1ª passada do alvo: `tpPips = saldo × tp_pct/100`; `useSL` zera o SL; `useTP` zera o TP; `reqPairs` filtra pares isolados) → pickers `renderExecPickers`/`pairsPicker`/`numRow` e rótulo `alvoTxt` em `renderPlan`/`confirmExecute` |
| Tamanho do lote: risco% **ou** ganho em $ | campos `size_mode`/`target_money`: `exec_bridge.plan` (valida faixa) → `DoPlan` (`byMoney`: `lot = (alvo÷pernas) / (tpPips × pipValue)`; teto de risco vira teto do alvo → `target_capped`) → linhas `exec-size`/`exec-money` em `renderExecPickers` e os totais `target_total`/`tp_money` em `renderPlan` |
| Onde um card aparece / largura da tela | uma `<section class="page">` por aba no `index.html`, com `.col` dentro (Trade: conta+dia \| execução em 2 colunas; Análise: card único do CSS cobrindo todo o espaço) + os `@media (min-width: 860px/1180px/1600px)` no fim do `styles.css` (860 = a navegação vira barra lateral e quem rola é o `main`; 1180 = Trade se parte em duas colunas com rolagem própria). No celular as `.col` são `display: contents` — card novo entra numa das duas e a ordem no mobile é a do HTML. No desktop **cada coluna rola sozinha** (a página não rola: `body` flex de altura fixa + `overflow-y: auto` na `.col`) |
| Criar uma aba nova | `PAGES.<nome> = {label, icon, mount, update, reset}` no seu próprio `.js` (carregado depois do `core.js`) + uma `<section class="page" data-page="<nome>">` no `index.html` + o arquivo no `SHELL` do `sw.js`. A barra de abas se monta sozinha a partir do `PAGES`; **não** há lista de abas escrita à mão |
| Por que a aba não atualiza | `render()` no `core.js` só chama o `update()` da aba **ativa** — de propósito. Aba escondida fica congelada e reidrata no `goTo()` |
| Troca de conta com a aba aberta | `switchAccount` no `core.js`: depois dos `reset()` ele chama o `enter()` da aba ATIVA. As páginas `live: false` (Metas, Reports, Diário, Config) só buscam no `enter()` — sem isso o reset as deixava com a tela da conta anterior até você sair da aba e voltar, com o seletor dizendo uma conta e a tela mostrando outra |
| Barra lateral / barra de abas / cromagem | `.shell` > `.side` + `<main>` no `index.html`. A MESMA marcação vira duas coisas por CSS: no celular a `.side` é a barra de cima e a `.tabbar` é fixa no pé; a partir de 860px a `.side` é a barra LATERAL e a `.tabbar` empilha dentro dela. Os botões continuam saindo do `PAGES` (`buildTabs` no `core.js`) — não há lista escrita à mão. **Cuidado:** `backdrop-filter` cria bloco de contenção para `position: fixed`, então no celular o vidro mora na `.side-top`, não na `.side` — senão a barra de abas desancora da janela e vai parar debaixo do cabeçalho |
| "O app parou de rolar" | `align-items` da `.page`. Quem dá altura à `.col` é o `stretch`; sem ele a coluna fica do tamanho do conteúdo, o `overflow-y: auto` nunca corta e — com o `body` em `overflow: hidden` — o que passa da dobra fica inalcançável. Três regimes, e todos têm que rolar: < 860px rola o documento, ≥ 860px rola o `main`, ≥ 1180px rola cada `.col` |
| Slider de um campo numérico | `numRow(..., sl)` em `live.js`. `sl = {min, max, step}` é linear; `{min, max, log: true}` é logarítmico (é o caso do ganho em $: numa régua linear 100/300/1000 caem no primeiro pixel). O valor arrastado passa por `passoBonito()`. O preenchido do trilho é `background-size: var(--fill)` — o JS só mexe numa custom property. **A faixa é reaplicada a cada `paint()` de propósito**: o teto de risco chega do `/api/exec/status` depois do primeiro render. Barra e campo podem ter limites DIFERENTES (pips: barra 5–500, campo até 20000) — a barra cobre o uso, o campo cobre o limite do backend |
| Seletores do painel de execução (ícones, cores) | `EXI` + `pickerRow`/`ccyPicker`/`numRow` em `live.js`, estilo em `styles.css` (`.exec-row`, `.pick`, `.ccy-pick`, `.exec-resumo`). Ícone é SVG inline em `currentColor`; `tone: "up"/"dn"` pinta o botão LIGADO pela semântica (comprar verde, vender e SEM SL vermelhos) em vez do azul do app. A bolinha de cada moeda usa `--c-USD`… — a mesma cor que ela tem no CSS e no IFM. Opção nova = mais um item na lista do `pickerRow`; **nada aqui altera o fluxo dry-run → confirmação → execute** |
| Vidro / gradiente / animação | `frontend/styles.css`. O topo do arquivo explica as três camadas: tokens (dois temas), **vidro** (blur de verdade só na cromagem fixa — topbar, abas, tela cheia, gate; os cards fazem o efeito com fundo translúcido + fio de luz + sombra, porque `backdrop-filter` sobre painel que repinta a cada tick do WS é caro) e **movimento** (`--e`/`--t1..3`, e um `prefers-reduced-motion` no fim que desliga tudo, aurora do fundo inclusive). Nada que redesenha a cada tick ganha animação de entrada — ela reiniciaria a cada segundo |
| "Sobrou espaço vazio no card" | grade de tiles em **flex-wrap** (`.rp-tiles`, `.mt-cards`, `.mt-gauges`): no `grid auto-fit` a última linha ficava pela metade, no flex quem sobrou estica. Gráfico de barras: `barChart(rows, {w})` recebe a largura do container (`clientWidth` do `#rp-body`/`#mt-body`) — sem ela quatro dias viravam quatro barrinhas no canto. Quantos tiles cabem num card é **container query** (`.card { container-type: inline-size }`), não media query: quem manda é a largura da coluna |
| Cores / tema claro-escuro | tokens no topo do `frontend/styles.css` (`:root` = escuro, `[data-theme="light"]` = claro); ciclo do botão em `applyTheme`/`cycleTheme`/`initTheme` no `core.js`; resolução inicial no script inline do `<head>` do `index.html`. Cor nova? **crie um token nos dois blocos**, não escreva hex na regra |
| Nova rota HTTP/WS | `backend/app/main.py` |
| Staleness (idade "DESATUALIZADO") | `config.py` (`stale_*`) + `state_reader.py` |
| Frequência/flicker de re-render no app | `scheduleRender()` (throttle) e a montagem de `sig` em `render()` |
| Config via `.env` | `backend/app/config.py` (classe `Settings`) |
| Contas (multi-conta) | `config.py` (`Account`, `get_accounts`, `resolve_account`) + `backend/accounts.json`; front: `initAccounts`/`switchAccount`. Papéis separados (dados num terminal, ordens noutro): `Account.data`/`.trade`/`.split` — `read_state` usa `data`, `read_account`/`read_day`/`exec_bridge` usam `trade`. Auto-start dos terminais (1 MT5/conta, prefixo Wine próprio): `deploy/mt5-launch.sh` + `mt5-autostart.desktop.example` (ou `mt5-terminal@.service`); passo-a-passo em `docs/setup.md` §3b |
| Somar mais um terminal/conta | terminal NOVO: `deploy/mt5-add-account.sh <id> "<rótulo>" [--role data\|trade\|both]` (prefixo + MT5 + copia/compila só o que o papel usa + autostart). Só a corretora de execução, aproveitando o terminal que já roda: `--role trade --data-from <id-da-conta-de-dados>` — a conta já entra no `accounts.json` e no seletor (o espelho é `--role data --trade-from`); ligar dois papéis numa conta depois: `add_account.py <id> <label> --data-dir A --trade-dir B` (o `--data-dir`/`--trade-dir` resolve id de conta registrada pelo PAPEL, prefixo Wine, pasta ou id do `--discover`). Terminal que JÁ existe: `deploy/add_account.py --discover [--write]` (acha os prefixos Wine e lê de quem cada um exporta). Os dois gravam pelo `add_account.py`: atômico, backup, não sobrescreve sem `--force` |
| Auto-deploy / serviço | `deploy/` (`update.sh`, `fm-app*.service/timer`, `update.bat`) |
| Rodar numa VPS (headless) | `deploy/vps-setup.sh` (bootstrap) + `fm-xvfb.service`/`xvfb-launch.sh` (display virtual) + `mt5-headless@.service` + `fm-x11vnc.service`; passo-a-passo em `docs/vps.md` |

> Mudou o shell do frontend (html/css/js)? **Bump do cache em `frontend/sw.js`**.
> Mudou um `.mq5`? **Recompilar** (Wine, um por vez) e **re-anexar** no MT5.

## Backend (`backend/app/`)

- **`main.py`** — FastAPI. Rotas `/api/state|account|day|ping|exec/*`, WS `/ws`
  (push por mudança: `_payload_sig` + `scheduleRender` do lado do cliente),
  `lifespan` sobe o `_equity_sampler`, monta o payload `{state, account, day}`.
- **`state_reader.py`** — `read_state()` lê/funde `css/ifm/atr` de `app_state/`,
  tolera JSON parcial (mantém último bom), marca `stale`/`age_s`.
- **`mt5_client.py`** — `read_account()`: usa a lib `MetaTrader5` se existir,
  senão `_read_account_file()` (o `account_state.json` do serviço). `stale_account` derruba p/ offline.
- **`day.py`** — fase 2: `group_baskets` (moeda+direção), `_closed_today`
  (do arquivo ou `history_deals_get`), `_costs_today` (custo avulso: entra no
  `net_total`, fora do `closed_total` pra este continuar batendo com as linhas
  da tela), `equity_sample` (curva intraday, persiste em `data/`).
  `CCY8` + `pair_currencies` (símbolo → par G8, `None` p/ BTCUSD/XAUUSD/índice)
  são a fonte única de "isto é par de cesta?" — o `exec_bridge` e o
  `history.py` importam daqui.
- **`journal.py`** — fase E: notas por dia e por trade em
  `backend/data/journal_<conta>.json` (escrita atômica, id de conta saneado
  para `../` não escapar da pasta). `put` apaga a entrada quando ela fica
  vazia, em vez de deixar linha fantasma. `by_tag` cruza etiqueta com o
  resultado do dia; `merge_days` casa as linhas do Reports com as notas e
  **mantém o dia que só tem nota** ("não operei porque…" é informação).
- **`goals.py`** — fase D: motor de regras. `normalize` (default + conserto),
  `load/save/upsert/delete` (`backend/data/challenges.json`, escrita atômica),
  `days_left`/`day_cap` (as duas contas), `evaluate` (checklist + metas do dia
  + drawdown) e `state` (recorta pelo `start_date` e funde `manual_days`).
  Progresso conta **regras cumpridas**, não lucro. Drawdown tem três bases
  (`static`, `trailing`, `eod_trailing`) e no trailing o piso sobe com o pico e
  nunca desce — **um dia bom aperta a folga do dia seguinte**. A folga do dia
  inclui o flutuante das posições abertas: a mesa mede equity, não espera
  fechar.
- **`goals_presets.py`** — pontos de partida do formulário (Oracle, dois
  passos, conta financiada, em branco). Preset novo = mais um dicionário.
- **`reports.py`** — fase C: `build()` monta o relatório do período.
  `equity_curve` reconstrói o saldo dos próprios lançamentos e **ancora no
  saldo atual** (com histórico completo o deslocamento é zero; cortado, é o que
  impede a curva de nascer do nada). `kpis` devolve DOIS totais: `net` (só
  trades — é sobre ele que win rate e profit factor fazem sentido) e
  `net_total` (com o custo avulso), que é o que a tela mostra grande **porque
  precisa bater com a soma da tabela de dias**. `by_basket` agrupa por DIA
  antes de aplicar `group_baskets`: jogado no mês inteiro, o agrupamento
  fundiria trinta cestas de USD numa só. `day_key`/`tz_offset` controlam onde
  o dia corta (0 = como o MT5 mostra; Metas passa o fuso da mesa).
- **`history.py`** — fase B: lê `history_state.json` e devolve **trades**, não
  deals. Três baldes e todo deal cai em um: `trades` (pareados por posição,
  com `gross`/`cost`/`net` separados), `cash` (depósito/saque/bônus — mexem no
  saldo sem ser resultado, nunca entram em regra) e `loose` (custo avulso).
  `reconcile()` confronta a soma de TODO deal com o saldo real: com histórico
  completo o depósito inicial é um deal, então a identidade é
  `Σ deals == saldo` — não precisa de "saldo inicial". Sem staleness de
  propósito: histórico não é dado ao vivo (quem diz que o terminal está vivo é
  o `account_state`), e o arquivo só é reescrito quando a história muda.
- **`exec_bridge.py`** — fase 3: `kill_get/set` (persist + espelho `app_cmd/kill.txt`),
  `plan/execute/close_basket` (escrevem `order_request.txt`, leem `order_result.json`), gates.
  Campos do `plan`: `ccy/dir/rr/risk_pct/tf` + `sl` (`0` = sem stop loss),
  `tp` (`0` = sem take profit, permitindo SL sem TP),
  `tp_mode` (`atr` = saldo do orçamento × `tp_pct`% [1..500%] | `open` + `open_offset` = stop na abertura e take amplitude × RR | `manual` + `tp_pips` = alvo fixo),
  `pairs` (pares específicos da cesta a isolar) e `size_mode` (`risk` = lote pelo `risk_pct` | `money` + `target_money` = lote
  pelo ganho que se quer buscar; o risco vira alvo/RR).
- **`config.py`** — `Settings` (`.env`): tokens, `MT5_FILES_DIR`, `mock`, `stale_*`, `exec_*`.
  Multi-conta: `get_accounts()` (de `accounts.json`, ou 1 conta `main` de `MT5_FILES_DIR`),
  `resolve_account(id)`. Rotas/WS aceitam `?account=id`.
  **Dois papéis por conta**: `Account.data` (indicadores) e `.trade` (conta +
  `app_cmd/`) — vêm de `data_dir`/`trade_dir`, ou os dois do `files_dir` quando
  um terminal só faz tudo. `.split` diz se estão separados.

## Frontend (vanilla, sem build)

Scripts **clássicos** (um escopo global só), nesta ordem no `index.html`:

- **`core.js`** — o shell: gate/token, WebSocket (`connect`), helpers de fmt e
  de fuso, tema, contas (`api`/`initAccounts`/`switchAccount`), **roteador de
  abas** e o `render()` raiz. Não desenha painel nenhum.
- **`live.js`** — as páginas **Trade** e **Análise**: todos os `render*` e a
  execução da fase 3.

Nada de módulos ES nem bundler — o porquê está no §2 do `ECOSSISTEMA.md`. Como
o escopo é um só, **`let`/`const` de mesmo nome em dois arquivos quebra o app
em runtime**; na dúvida, `grep` antes de declarar.

### Roteador (`core.js`)

Uma página se registra em `PAGES` e ganha aba automaticamente:

```js
PAGES.trade = { label, icon, mount(), update(payload), reset(), enter?, leave? };
```

`mount()` roda uma vez no boot (liga os handlers); `update()` só é chamado na
aba **ativa** — é isso que impede o gráfico de 500 barras de ser refeito a cada
tick do WS com o painel de conta na tela. `reset()` é a troca de conta. Rotas
são hash (`#/trade`): o backend serve o front com `StaticFiles(html=true)`, e
um refresh em `/analise` seria 404 sem rota catch-all.

Ordem dentro do `live.js`: `render*` de cada painel → execução (fase 3) →
registro das páginas (com o diffing por `sig`, um jogo por aba).

- **Tempo/fuso**: `dSrv` (MT5→Cuiabá), `dReal` (epoch→Cuiabá), `dOp` (dia operacional/broker), `hmSrv/hmReal`.
- **Painéis**: `renderAccount`, `renderDay` (+`eqSvg`), `renderCSS` (+`cssChart`), `renderIFM` (+`renderMetrics`), `renderATR`.
- **Gráfico CSS**: `cssChart` (SVG, separadores, escala, margem, linhas ±0.5 pontilhadas; `cutLeadingEmpty` corta barras vazias; `opts.hidden` filtra moedas; `opts.upto` trunca no playhead do replay + marcador), `keepScroll`, tela cheia (`openCssFs`/`renderCssFs`/`fsDims`), controles (`initCssControls`, `setCssShift`, `setCssPx`, `pickCssTf`). Na tela cheia: troca de TF (`fs-tabs`) e **isolar moedas** (`ccyLegend`/`toggleCcy`/`resetCcy`, estado em `cssFsHidden`, persistido). **Cursor/crosshair**: `attachCursor`/`toggleCursor`/`cursorFmt` (pointer→barra via `getScreenCTM`; mostra data/hora+valores; ctx em `cssCurCtx`, estado `cssCursorOn`; respeita o isolamento). **Replay (estilo MT5)**: `replayStep`/`replayLive`/`replayIdx`/`updReplay`/`scrollToMarker` (estado `cssReplayTime` = timestamp do playhead; painel/linhas congelam nele).
- **Loop de render**: `render(payload)` só redesenha o painel cujo `sig` (conteúdo visível) mudou; `scheduleRender` limita a ~1/s.
- **Execução**: `renderExecPickers` (+`numRow`: linhas de input numérico — alvo manual
  em pips e % do orçamento —, montadas uma vez pra não perder o foco), `doPlan`,
  `renderPlan` (+`alvoTxt`), `confirmExecute` (confirmação extra quando é sem SL),
  `doClose`, `toggleKill`, `initExec`.
- **Tema**: `initTheme`/`applyTheme`/`cycleTheme` (auto→claro→escuro, `fm_theme`
  no localStorage; "auto" apaga a chave e segue o `matchMedia`). O `<head>` já
  põe o `data-theme` antes da 1ª pintura; o `applyTheme` só repinta o ícone e a
  meta `theme-color` (lida do token `--bg`, pra não duplicar cor no JS).
- **Diário** (`diario.js`, `live: false`): bloco "por etiqueta" (`djTagBlock`),
  lista de dias e editor inline (`djEditor`). As escalas de 1–5 são botões, não
  `input[type=number]`: no celular acertar um número pequeno com o teclado é
  pior que tocar na bolinha.
- **Config** (`config.js`, `live: false`, **`tab: false`**): fora da barra, na
  engrenagem da topbar — cinco abas é o que cabe no polegar. O roteador conhece
  a rota normalmente, então `#/config` e refresh funcionam. `cfConta` monta o
  diagnóstico por conta. Contas continuam sendo editadas pela linha de comando:
  caminho errado derruba a leitura inteira, e o formulário só faria sentido com
  o app na mesma máquina.
- **Metas** (`metas.js`, `live: false`): lista de desafios, faixa "hoje"
  (`mtToday`), checklist (`mtChecks`), projeção (`mtProjection`), tabela de
  dias e o formulário (`mtFormHtml`/`mtColeta`). No `mtColeta`, campo de regra
  **vazio vira `null`, não zero**: "sem consistência" e "consistência de 0%"
  são coisas muito diferentes. O backend manda `unit` em cada check para a tela
  saber formatar (dia não tem centavo).
- **Reports** (`reports.js`, `live: false`): busca `/api/reports` ao entrar na
  aba (TTL de 1 min) e desenha. `rpTiles`/`rpEquity`/`rpDays`/`rpBaskets`/
  `rpSymbols`/`rpDurations`; o aviso vermelho no topo aparece quando a
  conferência do saldo não fecha — estatística incompleta é dita, não
  escondida. Página de coluna única: a classe `.page.one` no HTML solta a
  largura no desktop (a regra dos 620px da primeira `.col` é só das páginas
  de duas colunas).
- **`index.html`/`styles.css`**: markup das abas e dos cards + estilos (**todos
  por token**, ver a linha "Cores / tema" na tabela acima); `sw.js`: cache do
  shell — **liste o arquivo novo no `SHELL` e suba a versão**.

## MQL5 (`mql5/`) — funções-chave

Arquivos grandes; procure pela **função** (nomes estáveis) em vez de rolar.

- **`Include/StateExport.mqh`** — helper compartilhado: `SE_Num`, `SE_JsonEsc`, `SE_TfName`, `SE_Head`, `SE_WriteJson` (grava atômico tmp+FileMove).
- **`Indicators/CurrencySlopeStrength_v2_35_EXP.mq5`** (~1500 l) — CSS. Núcleo v2.35 = fórmula ORIGINAL do CSS (LWMA 21 + ATR 100 True Range estilo MT4, `slope=(tma-prev)/atr`, sem dividir pelo preço) em `PairSlopes`; `ComputeAt` (força/TF, kShift) agrega os slopes e passa por `NormVal` (escala, sem clamp artificial em ±0.98). Export: `SE_ComputeSeries` (hist até 800 barras; chama o próprio `PairSlopes`, e `SE_MaxSeries` encolhe o N até caber na profundidade real do TF — sem isso, no MN/TF alto o aquecimento de ~112 barras derrubava todos os pares e a série saía vazia), `SE_ExportCSS` (`gExportLive` faz cada TF usar a barra atual, independe do gráfico), `SE_Preload` (pré-carrega o histórico dos 28 pares nos TFs usados; resolve o MN/TF alto não popular fora do gráfico daquele TF; para por **profundidade** atingida — `SERIES_SYNCHRONIZED` não garante `want` barras — ou por platô, e re-aquece o par se o terminal descartar a timeseries), `OnTimer` (preload + export a cada 2s). `InpIgnoreFuture=true` (LWMA anti-repaint) por padrão; `false` volta à TMA centrada.
- **`Indicators/IFM_EXP.mq5`** (~2600 l) — IFM. `ComputeCurrencyStrength` (força), `MetRebuild` (anel de métricas, pesado), `RenderMetrics` (painel no gráfico), `SE_MetricsJson` (export MÉTRICAS-Z, espelha o render), `SE_ExportIFM` (força M5..D1 + métricas).
- **`Indicators/ATR_Orcamento_EXP.mq5`** (~420 l) — ATR. `BuildAll28` (auto-descobre os 28 pares), `IsG8Pair` (filtro `CURRENCY_BASE/PROFIT` **+** nome do símbolo — a declaração sozinha deixa passar CFD de cripto declarado com a moeda de margem, que pela dedup ainda tomava a vaga do par real; vale nos dois caminhos, auto e `InpSymbols` manual, e no símbolo do gráfico), `ComputeBudget` (orçamento/pips), `SE_ExportATR`. Default: 28 pares, D1.
- **`Services/AccountExport.mq5`** — serviço (sem gráfico): `ExportAccount`, `PositionsJson`, `ClosedTodayJson`, `CostsTodayJson` → `account_state.json` a cada 1s; `ExportHistory`/`HistoryJson` → `history_state.json` a cada `InpHistorySec` (60s) **e só quando a história mudou** (`gHistTotal`/`gHistLast`). `InpHistoryDays=0` = tudo; `InpHistoryMaxDeals` é o teto de segurança. `DealKind`/`DealEntry`/`DealMoney` classificam e somam.
- **`Experts/OrderBridge.mq5`** — EA fase 3: `BuildPairs` (cesta→pares), `ComputeBudget` (réplica do ATR), `DoPlan` (dry-run), `DoExecute`, `DoClose`, `OnTimer` (lê `app_cmd/`).

## Testes (`backend/tests/`)

`test_state_reader` (JSON parcial/staleness), `test_auth` (401/WS 4401),
`test_day` (cestas/equity), `test_account_file` (conta via arquivo),
`test_contract` (forma dos mocks == exporters), `test_exec_bridge` (kill/gates),
`test_add_account` (escrita do accounts.json pelo deploy/),
`test_history` (pareamento in/out, comissão nas duas pontas, comissão avulsa,
depósito fora do resultado, pips, e a conferência do saldo),
`test_reports` (win rate no líquido e não no bruto, profit factor sem perdas,
período vazio, drawdown pico-a-vale, fuso do dia, cesta por dia, e o cabeçalho
batendo com a soma da tabela),
`test_goals` (os casos do tracker Oracle conferidos um a um, `need_days` vs
`1/limite`, teto alcançável, as três bases de drawdown, flutuante na folga do
dia, e o CRUD do `challenges.json`),
`test_journal` (normalização de etiqueta, nota vazia apagada, dia com duas
marcas contando nas duas, id de conta que tenta escapar da pasta, e o
diagnóstico do `/api/diag`).
Rodar: `cd backend && .venv/bin/python -m pytest -q`.

## Convenções operacionais

- **Recompilar `.mq5`** (Wine, **um por vez** — dois seguidos colidem):
  `cd ".../MetaTrader 5" && wine MetaEditor64.exe /portable /compile:"MQL5\...\X.mq5" /log`
  (log em UTF-16LE). Depois **re-anexar** no MT5 (o `.ex5` em memória não recarrega sozinho).
- **`.ex5` não vão pro git** (cada máquina compila). `.env`, `.venv`, `data/`, `dist/` idem.
- **Auto-deploy**: `deploy/update.sh` (Linux/systemd) e `deploy/update.bat` (Windows) puxam do GitHub; só backend/frontend, nunca MT5.
