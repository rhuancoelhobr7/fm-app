# FM App

App pessoal (iOS via PWA) que espelha o estado dos indicadores do MetaTrader 5
e — nas fases futuras — executa ordens em cesta. Uso privado, um único usuário.

> **Antes de codar: leia `docs/ARCHITECTURE.md`** — mapa do projeto ("pra mudar
> X, mexa em Y"), evita varrer o repo. Histórico em `CHANGELOG.md` (atualize-o
> ao mudar algo relevante).

## Arquitetura (não mudar sem discutir)

```
iPhone (PWA)  ──HTTPS/WSS via Tailscale──►  FastAPI (esta máquina, Linux)
                                              │  lê JSONs         │ conta (pendente*)
                                              ▼                   ▼
                              MQL5/Files/app_state/*.json     Terminal MT5 (Wine)
                              (escritos pelos indicadores)   (conta, posições, ordens)
```

Na prática o MT5 roda NESTA máquina, via Wine em modo portátil:
`~/.wine/drive_c/Program Files/MetaTrader 5/` (MQL5/ fica aí dentro; o
backend Linux lê `MQL5/Files/app_state/` nativamente — ver `backend/.env`).
Compilar indicadores daqui: `wine MetaEditor64.exe /portable /compile:...`.
(*) Conta: a lib Python MetaTrader5 é só-Windows, então a conta vem do
serviço MQL5 `AccountExport` (account_state.json, mesmo padrão dos
indicadores). O backend usa a lib se ela existir; senão, lê o arquivo.

- Os indicadores `.mq5` em `mql5/Indicators/` são os originais do usuário
  **patchados** com funções `SE_Export*()` que escrevem JSON atômico
  (tmp + FileMove) via `mql5/Include/StateExport.mqh`.
- O backend NÃO recalcula nenhum indicador. Ele só lê os JSONs, funde,
  marca staleness e serve. A fonte da verdade dos números é o MT5.
- Um servidor só: FastAPI serve API + WebSocket + frontend estático.
  Exposição externa é 100% via Tailscale (nunca abrir porta no roteador).

## Regras invioláveis

1. **Nunca alterar as fórmulas dos indicadores.** Os patches `SE_` só leem e
   exportam. Qualquer mudança de cálculo é decisão do usuário, não do agente.
2. **Fase 1 é somente leitura.** Não existe (e não deve existir ainda) nenhuma
   chamada `order_send`, `order_check`, ou similar no backend.
3. **Quando a fase 3 (execução) começar:** toda ordem passa por
   (a) modo dry-run padrão, (b) kill switch global persistido em disco,
   (c) limite de exposição por moeda, (d) confirmação explícita no app.
   Nenhuma dessas quatro camadas é opcional.
4. Token da API nunca vai pro git (`.env` está no `.gitignore`).
5. Escrita nos arquivos de estado é exclusiva dos indicadores; o Python só lê.
6. **O número que vale é o líquido.** O P&L bruto do MT5 não é o P&L da conta:
   comissão, swap e taxa já saíram do saldo, e é o saldo que a mesa conta.
   Toda régua (dia válido, consistência, drawdown, alvo) roda no `net`; o
   `gross` pode aparecer ao lado, nunca decidir. Ver `docs/ECOSSISTEMA.md` §4.

## Rodar em desenvolvimento (qualquer SO, sem MT5)

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env      # editar: MOCK=1 e um API_TOKEN qualquer
python -m uvicorn app.main:app --reload --port 8420
# abrir http://localhost:8420 e colar o token
```

`MOCK=1` serve `backend/mock/*.json` (mesmo formato exato dos exporters) e
uma conta demo fake — dá pra desenvolver todo o frontend sem Windows/MT5.

## Rodar em produção (PC Windows com MT5)

Ver `docs/setup.md` (compilação dos .mq5, descoberta da pasta Files,
Tailscale, inicialização automática).

## Layout

```
mql5/Include/StateExport.mqh         helper de export JSON (compartilhado)
mql5/Indicators/*_EXP.mq5           indicadores patchados (canônicos do projeto)
mql5/Services/AccountExport.mq5     serviço: conta+posições+fechados do dia
mql5/Experts/OrderBridge.mq5        EA fase 3: executa comandos de app_cmd/
backend/app/exec_bridge.py         fase 3: kill switch, gates, protocolo
deploy/fm-app.service              systemd --user (backend sempre no ar)
deploy/mt5-add-account.sh          monta mais um terminal MT5 (--role data|trade|both)
deploy/add_account.py              grava o accounts.json (--discover, --data-dir/--trade-dir)
deploy/update.sh + *-update.*      auto-deploy: puxa do GitHub a cada 2 min
deploy/vps-setup.sh + fm-xvfb.*    VPS headless: MT5 em display virtual (docs/vps.md)
backend/app/config.py              settings (.env) + contas (accounts.json; data_dir/trade_dir)
backend/app/state_reader.py        lê/funde app_state/*.json (tolera parcial)
backend/app/css_export.py          export das linhas do CSS em PNG (por período/TF/moeda)
                                   -> backend/exports/ (gitignored), servido em /exports
backend/app/mt5_client.py          conta+posições (read-only nesta fase)
backend/app/day.py                 fase 2: fechados do dia, cestas, equity intraday
backend/app/history.py             histórico: deals -> trades (bruto/custo/líquido) + conferência
backend/app/reports.py             fase C: KPIs e agregações do período (dia, cesta, par, hora)
backend/app/goals.py               fase D: motor de regras das mesas (dias que faltam, teto do dia)
                                   + meta de lucro por calendário (conta própria: alvo, ritmo, semana/mês)
backend/app/goals_presets.py       presets de mesa (ponto de partida do formulário)
backend/app/journal.py             fase E: notas por dia/trade + soma por etiqueta
backend/app/main.py                rotas + WS + static
backend/mock/                      estados de exemplo p/ dev
frontend/core.js                   shell: token, WS, tema, contas, roteador de abas
frontend/charts.js                 primitivas de gráfico (linha, barras, heatmap)
frontend/reports.js                aba Reports: estatística do histórico
frontend/metas.js                  aba Metas: desafios de mesa e as metas do dia
frontend/diario.js                 aba Diário: notas por dia e o cruzamento por etiqueta
frontend/config.js                 Config (fora da barra): diagnóstico, tema, token
frontend/live.js                   páginas Trade e Análise (painéis + execução)
frontend/charts.js                 primitivas de gráfico (linha, barras, heatmap)
frontend/reports.js                aba Reports: estatística do histórico
docs/                              setup, roadmap
```

O frontend é vanilla JS **de propósito**: zero build, o `run.bat` é o deploy
inteiro. Não introduzir bundler/framework sem o usuário pedir. São `<script>`
clássicos num escopo global só (sem módulos ES): `core.js` primeiro, depois as
páginas. Aba nova = `PAGES.<nome> = {...}` + uma `.page` no HTML + o arquivo no
`SHELL` do `sw.js`. Projeto completo do ecossistema: `docs/ECOSSISTEMA.md`.

Mapa detalhado (arquivo→funções, tarefa→onde mexer): `docs/ARCHITECTURE.md`.

## Formato dos estados (contrato entre MQL e Python)

- `css_state.json`: `{ts, box, scale_max, tfs:[{tf, good, vals:{USD..NZD},
  dir:{USD..NZD}, hist:{t:[800 ts], vals:{USD..NZD:[800]}}}]}` — slope TMA
  normalizado, barra fechada (kShift=1); TFs = M5/M15/M30 fixos + os 5 do
  painel (dedup); `hist` são até 800 barras fechadas mais recentes (tamanho
  FIXO: o que o TF não tem vai zerado, e o app corta na hora de desenhar).
- `ifm_state.json`: `{ts, active:{sym,ifm,rank,conf}, gate_rank, gate_conf,
  tfs:[{tf, good, vals:{USD..NZD}} p/ M5..D1], metrics:{vel_k, zvel_n,
  thr:{zs,zvel,cesta}, late_hour, score_cut, by_ccy:{CCY:{zmov, zhist,
  consumo, score, rank_h1, cesta_tot, leader}}, tfs:[{tf, tarde,
  rows:{CCY:{s, zs, vel, zvel, acel, cesta, mtf, veto, cand, alerta}}}]}}`
  — força 0–100 (50 = neutro) em H1/H4/D1 + vista MÉTRICAS-Z completa
  (M5..D1, mesmos números do RenderMetrics; NaN vira null).
- `atr_state.json`: `{ts, tf, windows, warn_pct, danger_pct,
  rows:[{sym, ok, orc, andou, saldo, net, pips, uso, status}]}`.
- **Cabeçalho comum** (`SE_Head`): `{ts, ts_local, ts_gmt, ts_srv}` — `ts`
  (TimeCurrent) é o relógio do SERVIDOR MT5 (UTC+2/+3 na prática), **não é
  epoch UTC**, e é a hora do ÚLTIMO TICK: com o mercado fechado ele **congela**
  enquanto o resto do mundo anda. `ts_gmt` (TimeGMT) e `ts_srv`
  (TimeTradeServer, hora do servidor CALCULADA pelo relógio do PC) saem os dois
  do relógio da máquina e não congelam — **o offset do servidor é
  `ts_srv − ts_gmt`, nunca uma conta em cima do `ts`**. Estimar por `ts` fazia
  o fuso derreter no fim de semana (domingo de manhã, ~40h de erro: a abertura
  do dia aparecia 16h adiantada no gráfico do CSS). Sem `ts_srv` (exporter
  antigo) o backend ainda tenta `ts − ts_gmt` e `ts − mtime`, mas recusa o que
  não couber num broker real (±9h).
- `account_state.json` (serviço AccountExport): `{ts, ts_local, ts_gmt, connected,
  account:{login, server, currency, balance, equity, margin, margin_free,
  profit, leverage}, positions:[{ticket, symbol, type, volume, price_open,
  price_current, sl, tp, profit, time}], closed_today:[{ticket, symbol,
  type, volume, profit, time}],
  costs_today:[{ticket, kind, symbol, amount, time}]}`
  — `type` do fechado é a direção da posição ORIGINAL (deal de saída
  invertido); profit do fechado inclui comissão+swap+taxa. `costs_today` é o
  custo de hoje que o `closed_today` NÃO conta: (a) comissão/swap que a
  corretora lança como deal próprio, sem símbolo, e (b) `kind:"open"` = a
  comissão de abertura de posição ainda aberta, que sai do saldo na hora de
  abrir. Sem os dois o total do dia fica otimista.
- `history_state.json` (serviço AccountExport, arquivo à parte porque o
  account_state é reescrito a cada 1s): `{ts, ts_local, days, from,
  deals_total, complete, deals:[{ticket, position, symbol, kind, entry,
  volume, price, profit, commission, swap, fee, time}]}` — **todo** tipo de
  deal, não só compra/venda: `kind` ∈ buy|sell|balance|credit|charge|
  correction|bonus|commission|interest|buy_canceled|sell_canceled|other, e
  `entry` ∈ in|out|inout|out_by (vazio fora de trade). Manda entrada **e**
  saída: sem a entrada não há duração de trade nem a comissão de abertura.
  As quatro pontas do dinheiro vão CRUAS e separadas — quem soma é o backend.
  `days=0` = tudo que o terminal tem; `complete` diz se dá para conferir a
  soma contra o saldo. Regravado só quando a história muda (dirty check).

Mudou um exporter? Atualizar TAMBÉM o mock correspondente e este contrato.

## Roadmap

- [x] **Fase 1 — Painéis read-only**: exporters + backend + PWA.
- [x] **Fase 2 — Conta rica**: fechados do dia (`history_deals_get`), P&L por
  cesta agrupado por (moeda, direção) em `day.py`, equity intraday amostrado
  a 30s (persiste em `backend/data/`, fora do git). Rota `/api/day` + WS.
  Mudou o shell do frontend? Bump da versão do cache em `sw.js`.
- [x] **Fase 3 — Execução da cesta**: EA `OrderBridge` (Experts/) executa;
  backend só orquestra via `MQL5/Files/app_cmd/` (order_request.txt →
  order_result.json). Montador no EA: moeda+direção → pares do Market
  Watch (com opção de **isolar pares** específicos ou operar pares avulsos);
  TP = pips do orçamento ATR (réplica do ComputeBudget, TF D1/W1) —
  fatia customizável via `tp_pct`% (agora aceita mais de 100%, até 500%), alvo ancorado na abertura dos pares (`tp_mode=open`, stop a X pips da abertura e take = amplitude × RR), **ou** alvo manual em pips (`tp_mode=manual`), SL = TP/RR. Lote: `size_mode=risk` → risco% ÷ pares
  válidos; `size_mode=money` → ganho alvo em dinheiro (`target_money`) ÷ pares,
  e o risco cai onde cair (alvo/RR, clampado pelo teto: quem encolhe é o alvo,
  `target_capped`). Encurtar ou alongar o alvo não
  mexe no risco: o SL acompanha (alvo/RR) e o lote se ajusta na proporção inversa.
  O SL e o TP são **opcionais e independentes**:
  - `sl=0`: ordem vai sem stop e o lote segue dimensionado pela distância de referência TP/RR (perda destravada).
  - `tp=0`: ordem vai **com stop loss mas sem take profit** (`use_tp=False`), permitindo saída manual no lucro com proteção de stop garantida.
  As 4 camadas da regra 3 estão em
  `exec_bridge.py` + EA: dry-run (plan ≠ execute), kill switch persistido
  (backend/data/kill_switch.json ⇄ app_cmd/kill.txt), exposição
  (max_open_pairs_per_ccy + teto de risco%), confirmação no app.
  EXEC_ENABLED=0 no .env mantém só o dry-run. Exceção à regra 5: o
  backend ESCREVE em app_cmd/ (comandos); app_state/ segue só-leitura.
- [x] **Ecossistema (`docs/ECOSSISTEMA.md`)**: o one-page virou app com abas —
      A=shell, B=histórico+líquido, C=Reports, D=Metas, E=Diário+Config.
- [ ] **Fase 4 — Alertas**: regras (fora da box + IFM alinhado + orçamento OK)
  → web push (iOS ≥16.4 suporta push em PWA instalada).

## Testes rápidos

```bash
# smoke do backend em mock (deps de teste: pip install -r requirements-dev.txt)
cd backend && python -m pytest -q   # backend/tests/: state_reader, staleness, auth
curl -s "http://localhost:8420/api/state?token=SEU_TOKEN" | python -m json.tool
```

Ao criar testes, cobrir primeiro: state_reader com JSON parcial/corrompido,
staleness, e auth 401.
