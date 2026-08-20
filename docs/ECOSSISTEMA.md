# FM App — de one-page a ecossistema

Projeto (ainda **não** implementação) da virada do app: hoje é uma tela só com
seis cards; passa a ser um app com abas, com duas funções novas — **Reports**
(estatística do que já foi operado) e **Metas** (desafios de mesa proprietária
e o que eles exigem de mim hoje).

Este documento é a decisão de arquitetura. Enquanto ele não estiver aprovado,
nada aqui vira código. Ao implementar, o `CLAUDE.md` e o `docs/ARCHITECTURE.md`
recebem as entradas correspondentes e este arquivo fica como o "porquê".

---

## 0. O que muda, em uma frase

O `render()` deixa de desenhar tudo o tempo todo e passa a desenhar **a aba
ativa**; o backend ganha três leitores novos (`history`, `goals`, `journal`); o
`AccountExport.mq5` ganha um segundo arquivo de saída (`history_state.json`)
com **todo tipo de deal**, não só os de trade; e o app inteiro passa a raciocinar
em **líquido** — comissão e swap deixam de ser detalhe e viram grandeza de
primeira classe (§4). Nenhuma regra inviolável do `CLAUDE.md` é tocada.

---

## 1. Navegação

Seis destinos, decididos:

| Aba | Rota | Conteúdo |
|---|---|---|
| **Trade** | `#/trade` | Conta, Dia (equity intraday, cestas, fechados), Execução |
| **Análise** | `#/analise` | CSS (+ tela cheia/replay), IFM (+ Métricas-Z), ATR |
| **Reports** | `#/reports` | Estatística histórica — o "Upcomers" da coisa |
| **Metas** | `#/metas` | Desafios das mesas, regras e o que elas pedem hoje |
| **Diário** | `#/diario` | Notas por dia e por trade |
| Config | `#/config` | Contas MT5, tema, token, staleness, diagnóstico |

**Barra inferior com 5 abas** (Trade, Análise, Reports, Metas, Diário) — o
padrão que o iOS ensinou o polegar a usar, e cinco é o máximo que cabe sem
virar alvo pequeno. **Config sai da barra**: vira a engrenagem na `topbar`, ao
lado do tema e do seletor de conta, que é onde ele já mora hoje de fato.

No desktop a barra sobe para o topo (linha de abas sob a `topbar`) e as duas
colunas independentes de hoje continuam valendo dentro de cada aba.

**Roteador por hash** (`#/reports`), não History API: o backend serve estático
com `StaticFiles(html=True)` e um refresh em `/reports` daria 404 sem rota
catch-all no FastAPI. Hash não pede nada do servidor, funciona offline pelo
`sw.js` e é uma dúzia de linhas.

### Por que separar Trade de Análise
Não é estética: no celular a página de hoje tem uns 4.000 px de rolagem, e o
`render()` redesenha CSS+IFM+ATR a cada tick do WS mesmo quando você está
olhando o painel de conta. Com abas, **só a aba viva recebe `update()`** — menos
trabalho por frame, menos bateria, e o gráfico CSS (o mais caro) só desenha
quando está na tela.

---

## 2. Frontend: como quebrar o `app.js` sem trair o "zero build"

`frontend/app.js` tem 1.185 linhas. Somando Reports, Metas, Diário e Config,
passaria fácil de 3.000 num arquivo só — o que já dificulta achar coisa hoje.

**Decisão: vários `<script>` clássicos, sem módulos ES, sem bundler.** Um
escopo global compartilhado, carregados em ordem no `index.html`:

```
frontend/
  core.js      gate/token, api(), WebSocket, helpers de fmt e fuso, tema,
               contas, roteador + registro de páginas
  live.js      renderAccount, renderDay, renderCSS (+chart/fs/replay),
               renderIFM (+Métricas-Z), renderATR, execução   [= app.js de hoje]
  reports.js   página Reports
  metas.js     página Metas
  diario.js    página Diário
  config.js    página Config
  charts.js    primitivas de gráfico reusadas (linha, barras, donut, gauge)
```

Não vou converter para `type="module"`: as ~100 funções de topo do `app.js`
atual se chamam entre si por nome global e a conversão seria um diff enorme em
código que funciona, para ganhar isolamento de escopo que uma convenção de
prefixo já resolve. O preço é disciplina de nomes — aceito.

> `sw.js` passa a cachear todos os arquivos novos e **a versão do cache sobe**
> (regra que já existe no `CLAUDE.md`).

### Contrato de página

Cada página se registra num objeto único. É todo o "framework" que existe:

```js
PAGES.reports = {
  label: "Reports",
  icon: "…",
  live: false,          // true = quer receber os frames do WebSocket
  mount(root) {},       // monta o DOM uma vez (na primeira visita)
  update(payload) {},   // frame novo — só é chamado se a aba estiver ativa
  enter() {}, leave() {} // opcionais: assinar/desassinar coisas caras
};
```

O roteador guarda um `<div class="page">` por aba dentro do `<main>`, esconde
todos menos o ativo (`hidden`), e chama `update()` só no ativo. Ao trocar de
aba, chama `update(last)` uma vez para a aba nova sair do estado congelado.

`live: false` (Reports, Metas, Diário, Config) significa que a página busca o
que precisa por `fetch` ao entrar, com refresh manual — não faz sentido
recalcular estatística de 90 dias a cada 300 ms.

### Reuso obrigatório
- `eqSvg()` do `live.js` generaliza para `charts.lineChart(pts, opts)` e serve a
  curva de saldo do Reports.
- O gráfico de barras por dia do tracker HTML vira `charts.barChart()` e é usado
  em Reports **e** em Metas.
- **Nenhuma cor literal.** Toda cor nova é token novo nos *dois* blocos do
  `styles.css` (`:root` e `[data-theme="light"]`).

---

## 3. O histórico — a peça que falta

Hoje o app enxerga **só o dia corrente** (`closed_today`). Reports e Metas
precisam de semanas.

### 3.1 MQL5: `AccountExport.mq5` ganha um segundo arquivo

Arquivo **separado** do `account_state.json` de propósito: aquele é reescrito a
cada 1 s e lido a cada 300 ms; enfiar o histórico inteiro nele seria pagar esse
custo o tempo todo por um dado que muda quando um trade fecha.

```
MQL5/Files/app_state/history_state.json      (novo)
```

**Janela: ilimitada por padrão** (`InpHistoryDays = 0` → `HistorySelect(0, …)`,
tudo que o terminal tem). O que torna isso barato não é o tamanho do arquivo —
10 mil deals dão ~2 MB, irrelevante — é **não reescrever à toa**: o serviço
guarda `HistoryDealsTotal()` e o ticket do último deal e só regrava quando um
dos dois muda. Histórico parado = zero escrita, zero custo de montar string.
Regravar 2 MB a cada 60 s por nada é que seria caro.

Os tetos reais não são nossos: o terminal só tem o que a corretora serve, e
conta nova não tem passado nenhum. `InpHistoryDays = N` continua disponível
para cortar de propósito.

```json
{
  "ts": 1755720000, "days": 0, "from": 0, "complete": true,
  "deals": [
    {"ticket": 88231, "position": 44120, "symbol": "EURUSD",
     "kind": "sell", "entry": "out", "volume": 0.10, "price": 1.08710,
     "profit": 29.0, "commission": -0.7, "swap": -0.12, "fee": 0.0,
     "time": 1755507200},
    {"ticket": 88301, "position": 0, "symbol": "",
     "kind": "commission", "entry": "", "volume": 0.0, "price": 0.0,
     "profit": 0.0, "commission": -4.20, "swap": 0.0, "fee": 0.0,
     "time": 1755511000}
  ]
}
```

**Exporta TODO deal, não só os de trade.** Este é o ponto que mudou depois da
sua observação sobre comissão e swap, e é o motivo de o segundo exemplo acima
existir. O `ClosedTodayJson` de hoje faz `if(sym == "") continue;` e descarta
quem não é `DEAL_TYPE_BUY/SELL` — ou seja, joga fora exatamente os deals de
comissão avulsa, swap avulso, depósito e saque. Para o painel do dia isso
passa; para bater com o extrato da mesa, não passa.

- `kind` vem do `DEAL_TYPE` inteiro: `buy` · `sell` · `balance` · `credit` ·
  `charge` · `correction` · `bonus` · `commission` (as cinco variantes —
  avulsa, diária, mensal, agente diária, agente mensal) · `interest`.
- `entry` (`in` / `out` / `inout` / `out_by`) só faz sentido em deal de trade;
  nos outros vai vazio.
- **Entradas e saídas**, com `position_id`. Sem o deal de entrada não existe
  duração de trade — e duração é metade dos cards do Reports. Também não
  existe a comissão de abertura, que muitos brokers cobram nas duas pontas.
- `profit` / `commission` / `swap` / `fee` vão **crus e separados**. O
  `closed_today` soma os quatro num campo só; aqui quem soma é o backend,
  porque o Reports precisa mostrar o custo como linha própria.
- Inputs novos: `InpHistoryDays = 0`, `InpHistorySec = 60`.

### 3.2 Backend: `backend/app/history.py`

```python
read_history(files_dir, account_id) -> {"ts", "stale", "age_s",
                                        "trades": [...], "cash": [...],
                                        "loose": [...]}
```

Pareia os deals de trade por `position_id` e devolve **trades**, não deals:

```json
{"position": 44120, "symbol": "EURUSD", "type": "buy", "volume": 0.10,
 "open_time": 1755500000, "close_time": 1755507200, "duration_s": 7200,
 "open_price": 1.08420, "close_price": 1.08710,
 "gross": 29.0, "commission": -1.40, "swap": -0.12, "fee": 0.0,
 "cost": -1.52, "net": 27.48, "pips": 29.0}
```

`commission` soma as duas pontas (entrada + saída) — é por isso que o deal de
entrada precisa vir no export.

O que não é trade vai para dois baldes próprios, em vez de ser descartado:

- `cash` — `balance`, `credit`, `bonus`: depósito, saque, prêmio. Mexem no
  saldo e **não** são resultado de operação.
- `loose` — comissão, swap e taxa avulsos, sem posição. Não são de trade
  nenhum, mas são dinheiro que saiu: entram no líquido **do dia em que
  caíram**.

Cache com TTL e por `mtime` (o arquivo agora só muda quando há deal novo).
Tolera JSON parcial/corrompido igual ao `state_reader` — mantém o último bom.
Posição ainda aberta (só tem deal `in`) entra com `close_time: null` e fica
fora das estatísticas de fechado. Reaproveita `pair_currencies`/`CCY8` do
`day.py` — a fonte única de "isto é par de cesta" continua sendo aquela.

### 3.3 Sem ledger persistido — decidido

Você optou pelo export rolling do MT5 sem ledger acumulado no backend, e
confirmou que desafio encerrado **não** precisa continuar visível depois que a
conta MT5 sumir. Então isso está resolvido, não é mais pendência: o histórico
vive no terminal, e quando a mesa encerra a conta aquele passado vai junto.

A costura fica pronta de qualquer forma, porque sai de graça: `read_history()`
é a única porta de entrada dos trades, então passar a acumular em
`backend/data/trades_<conta>.jsonl` depois seria um acréscimo dentro desse
módulo, sem tocar rota, front ou contrato.

## 4. Bruto, custo e líquido

O P&L bruto do MT5 **não** é o P&L da conta, e é o da conta que a mesa olha.
Toda regra de mesa — dia válido, consistência, drawdown, alvo — roda sobre a
variação de saldo, e a variação de saldo já levou comissão e swap. Um número
errado aqui contamina Reports e Metas ao mesmo tempo, então isto é seção
própria e não uma nota de rodapé.

### 4.1 As quatro grandezas

| | é | serve para |
|---|---|---|
| `gross` | soma de `DEAL_PROFIT` | ver a qualidade da entrada, isolada do custo |
| `cost` | comissão + swap + taxa, das duas pontas, mais os avulsos do dia | ver o arrasto, e quanto ele come da meta |
| `net` | `gross + cost` | **é este que a mesa conta.** Toda régua roda nele |
| `cash` | depósito, saque, bônus | mexe no saldo sem ser resultado — nunca entra em regra |

**Padrão do app: `net` em todo lugar.** `gross` aparece ao lado, no Reports, e
em lugar nenhum decide regra.

### 4.2 A conferência que fecha a conta

Existe uma identidade que tem que valer sempre:

```
saldo_inicial + Σ net (trades) + Σ loose + Σ cash  ==  saldo_atual
```

Se não fecha, alguma coisa não está sendo capturada — comissão que o broker
lança num tipo de deal que não estou lendo, correção, taxa de inatividade. O
app **não pode** seguir mostrando estatística nesse estado como se estivesse
certa.

Então `history.py` calcula essa diferença e devolve `reconcile: {expected,
actual, diff, ok}`, e o Reports ganha um bloco de conferência que mostra
`ok` ou grita a diferença em dinheiro. Vale o mesmo espírito do `stale` dos
indicadores: é melhor a tela dizer "este número não bate" do que mentir com
confiança.

### 4.3 A consequência prática, que é o motivo disto tudo

Um dia fecha **+$260 bruto**. A cesta tinha 6 pernas, $3 de comissão por perna
nas duas pontas: **−$18**. O dia foi **+$242 líquido**.

Num desafio de 50k com piso de 0,5%, o dia válido pede $250. Esse dia **não
conta** — e no bruto parecia que contava. É exatamente o erro que o app existe
para impedir.

Daí duas coisas no motor de Metas:

- **A meta do dia é líquida**, e a tela mostra também a **meta bruta**
  correspondente: `meta_bruta = meta_líquida + custo_previsto`. Sem isso você
  mira no número errado.
- **A comissão é regra da mesa, não estimativa** — ver §4.4.

### 4.4 A comissão é uma regra da mesa

Isto corrige uma premissa errada da primeira versão deste documento. Eu tratei
a comissão como característica da corretora, a ser descoberta medindo o
histórico. Não é: **a mesa publica o valor no regulamento** — a Upcomers tem
regra fixa sobre isso. É um número conhecido e contratual, igual ao alvo de
lucro e ao limite de drawdown.

Consequências:

- `commission_per_lot` mora em **`rules`**, junto das outras regras do desafio,
  e não num `cost_model` estimado por conta. Vem preenchido no preset da mesa,
  como todo o resto.
- **O problema de conta nova desaparece.** O valor é conhecido antes do
  primeiro trade, então a meta bruta está certa desde o dia 1. A pergunta que
  eu tinha feito ("e quando não há histórico de onde estimar?") não existia.
- A medição do histórico **não some — muda de papel**. Em vez de ser a fonte do
  número, vira **conferência dele**: `history.py` calcula o
  `commission_per_lot` realmente cobrado (mediana de `commission ÷ volume`) e o
  motor compara com o declarado na regra. Divergiu, a tela avisa.

Essa divergência é informação de verdade, não paranoia de programador: ou eu
digitei a regra errada ao cadastrar o desafio, ou a mesa está cobrando
diferente do que publicou. Os dois casos você quer saber, e nenhum dos dois
aparece sozinho. Mesmo espírito da conferência do §4.2 — a tela fala quando
a realidade discorda do que ela supõe.

### 4.5 Onde isto já está certo, e onde não está

`ClosedTodayJson` no `AccountExport.mq5` já soma `profit + commission + swap`,
então o painel **Dia** de hoje já é líquido — bom. Mas ele descarta deal sem
símbolo e deal que não é `BUY`/`SELL`, então **comissão e swap avulsos ele não
vê**. Se a sua corretora lança comissão como deal separado, o painel do dia já
subestima o custo hoje.

Isso é conserto de uma linha (`kind` novo, somado ao total do dia) e entra na
**fase B**, junto com o export — não faz sentido descobrir o problema no
Reports e deixar o painel principal errado.

## 5. Página **Reports**

Estatística do que já aconteceu. Sem regra de mesa aqui — regra de mesa é a
página Metas. Reports responde "como eu opero", não "estou passando no
desafio".

### Cabeçalho
Seletor de período (**Hoje · 7d · 30d · 90d · Tudo · custom**) + seletor de
conta (o mesmo da `topbar`). O período é o único estado da página e vai no
`localStorage`.

### Blocos

**1 — Curva de saldo**
Saldo acumulado no período (linha), com a barra de P&L de cada dia por baixo.
Fonte: soma acumulada dos trades fechados a partir do `balance` atual do
`account_state` andando para trás. Marcadores de saque quando existirem.

**2 — KPIs** (a fileira de tiles)
Tudo em **líquido**, com o bruto ao lado onde couber: P&L do período (net, e o
gross em cinza embaixo) · **custo total** e **custo como % do bruto** — o
arrasto, que na cesta de 6–7 pernas não é detalhe · nº de trades · **win rate**
(no líquido: trade que fechou +$2 bruto e −$3 de comissão é perda) · **profit
factor** · **expectancy** por trade · média de ganho / média de perda · melhor e
pior trade · **maior sequência** de ganhos e de perdas · **max drawdown** do
período · **recovery factor**.

**3 — Por dia**
Tabela + gráfico de barras: data, resultado, acumulado, nº de trades, melhor e
pior trade do dia, duração média. É o coração do que o tracker HTML fazia à
mão, agora com dado real.

**4 — Por cesta** *(o bloco que a Upcomers não tem e eu preciso)*
`group_baskets()` aplicado ao histórico: performance por **(moeda, direção)** —
quantas cestas de USD-buy, taxa de acerto, P&L médio, quantas pernas em média.
É como a estratégia deste app realmente opera; par isolado é só o detalhe.

**5 — Por par / direção / horário**
Tabela por símbolo (trades, win rate, P&L, pips) e um heatmap
**hora × dia da semana** com o P&L — é o "Volatility Activity" da referência,
mas dizendo algo útil: em que janela eu ganho dinheiro.

**6 — Duração**
Distribuição do tempo em mercado e P&L cruzado com duração (segurar mais tempo
ajuda ou atrapalha?). Aqui o swap aparece com peso: posição carregada vira
custo por dia, e é neste bloco que isso fica visível.

**7 — Conferência**
O bloco pequeno e chato que evita relatório bonito e errado: saldo inicial,
soma dos trades, soma dos avulsos, soma do caixa, saldo esperado, saldo real,
diferença. Verde quando fecha; quando não fecha, mostra a diferença em dinheiro
e diz que os números acima estão incompletos (§4.2).

### Onde a conta é feita
**No backend.** `GET /api/reports?range=30d&account=main` devolve os agregados
prontos. O front só desenha. Motivo: iPhone não deve varrer milhares de trades
em JS a cada troca de aba, e a mesma agregação é usada pelo motor de Metas — se
o cálculo morar no front, ele vira duas implementações que divergem.

---

## 6. Página **Metas**

Cadastro dos desafios de mesa, com as regras de cada um, e a tradução disso em
**o que eu tenho que fazer hoje**.

### 6.1 Modelo do desafio

Motor **genérico com presets** — regras como dados, não como código. Cada mesa
nova é um formulário, não um patch.

```json
{
  "id": "oracle50k",
  "label": "Upcomers Oracle 50k",
  "firm": "Upcomers",
  "account_id": "main",
  "goal": "payout",
  "start_balance": 50000,
  "start_date": "2026-08-01",
  "day_tz": "UTC",
  "rules": {
    "profit_target_pct": null,
    "min_total_profit_pct": 1.0,
    "min_trading_days": 5,
    "min_day_profit_pct": 0.5,
    "consistency_max_day_pct": 20,
    "max_daily_loss_pct": 4,
    "max_total_loss_pct": 8,
    "drawdown_basis": "static",
    "deadline_days": null,
    "payout_cycle_days": 14,
    "commission_per_lot": 3.0,
    "commission_sides": 2
  },
  "plan": { "daily_target": 300, "rr": 2, "max_risk_pct": 2,
            "pairs_per_basket": 6 },
  "pnl_basis": "net",
  "manual_days": []
}
```

- `goal`: `"challenge"` (passar de fase — a régua é `profit_target_pct`) ou
  `"payout"` (liberar saque — a régua são os mínimos + consistência).
- `drawdown_basis`: `static` (do saldo inicial) · `trailing` (do pico de equity)
  · `eod_trailing` (do pico de saldo no fim do dia). As três existem no mercado
  e a diferença muda o número na tela, então é campo, não suposição.
- `day_tz`: **o "dia" é do fuso da mesa, não do meu.** A Oracle conta UTC
  00:00–23:59; outras contam horário do servidor. Errar isso faz um trade das
  22h de Cuiabá cair no dia errado e estragar tanto "dias válidos" quanto
  consistência. Campo por desafio, default UTC.
- `manual_days`: escotilha para lançar à mão dias operados antes do app existir
  (é o `Lucro anterior à tabela` do tracker, generalizado). Entram na conta
  marcados como manuais.
- `pnl_basis`: `net` por padrão, e é o que a Upcomers usa. Fica como campo
  porque mesa que conta bruto existe — mas o default nunca é o que engana.
- `rules.commission_per_lot` + `commission_sides`: **é regra da mesa**, copiada
  do regulamento junto com as outras (§4.4). Já vem no preset. `commission_sides`
  diz se a mesa cobra só na abertura (`1`) ou nas duas pontas (`2`) — muda o
  custo pela metade, então não dá para supor.
- `plan.pairs_per_basket`: quantas pernas você costuma montar. É seu, não da
  mesa — por isso mora no `plan`. Com os três, o custo previsto do dia é
  `commission_per_lot × lote × pernas × lados`, e a meta bruta sai daí.

**Presets** em `backend/app/goals_presets.py` — começa com Upcomers Oracle 50k
(as regras do tracker) e um genérico "2 fases 8%/5%". Escolher preset preenche
o formulário; tudo continua editável.

Persistência: `backend/data/challenges.json` (o `backend/data/` já está no
`.gitignore`, como `kill_switch.json` e a curva de equity).

### 6.2 O motor — `backend/app/goals.py`

```python
evaluate(challenge, trades, account) -> estado
```

Devolve, para cada desafio:

```json
{
  "days": [{"date","pnl","trades","valid","cum","share_pct","manual"}],
  "totals": {"profit","best_day","valid_days","best_day_pct","peak_equity"},
  "checks": [
    {"id":"min_days","label":"5 dias válidos","ok":false,
     "current":3,"need":5,"note":"faltam 2 dias com ≥ $250"}
  ],
  "commission_check": {"declared": 3.0, "measured": 3.05, "ok": true},
  "targets": {
    "day_target": 300, "day_target_gross": 318.0,
    "day_cap": 431.20, "day_cap_gross": 449.20, "day_stop": -300,
    "est_cost_per_day": -18.0,
    "days_left": 3, "eta_date": "2026-08-25",
    "dd_room_today": 1720.0, "dd_room_total": 3900.0
  },
  "status": "ok"
}
```

`status`: `ok` · `atencao` (perto de um limite) · `violado` · `liberado`.

Todo número de `targets` é **líquido**, com o par `_gross` ao lado para o que
você de fato tem que ver no terminal enquanto opera. `est_cost_per_day` é a
ponte entre os dois, vinda do `cost_model`.

**As duas contas que importam** (portadas do tracker HTML, agora sobre trades
líquidos e reais):

- `days_left` — menor número de dias na minha meta que ainda faltam para
  satisfazer *todas* as regras ao mesmo tempo (mínimo de dias válidos, lucro
  total mínimo, e consistência: `T + k·M > D · max(B, M)`).
- `day_cap` — **o teto de hoje**: o maior resultado que ainda *não* aumenta
  `days_left`. Sai da regra de consistência. Com lucro acumulado `T`, limite `L`
  (0,20 na Oracle) e o dia de hoje valendo `x`, a regra exige
  `x / (T + x) < L`, ou seja `x < L·T / (1 − L)` — que com `L = 0,20` é `T/4`.
  Contando os `k − 1` dias de meta `M` que ainda virão depois de hoje, o teto
  fica `x < L·(T + (k−1)·M) / (1 − L)`. É o número que evita o erro clássico —
  o dia bom demais que empurra o saque para longe.

Ambas ficam **cobertas por teste** desde o primeiro commit
(`backend/tests/test_goals.py`): é aritmética com dinheiro real, não é lugar
para confiar no olho.

### 6.3 A tela

- **Lista de desafios** (cards): mesa, saldo, barra de progresso do objetivo,
  status colorido, dias restantes.
- **Detalhe de um desafio**:
  - *Faixa "hoje"*: meta do dia (líquida, com a bruta embaixo) · **teto do
    dia** · stop sugerido · folga do DD diário · folga do DD total · custo
    estimado da cesta. É a faixa que eu olho antes de abrir posição.
  - *Checklist de regras*: uma linha por regra, com quanto falta em número.
  - *Tabela de dias* + barras, com a linha da meta — o tracker HTML, alimentado
    sozinho, com a coluna "% do total" e o selo de dia válido.
  - *Projeção*: no ritmo atual, saque/aprovação em tal data.
- **Novo desafio**: preset → formulário → salva.

### 6.4 O que a página **não** faz na v1

Você escolheu só o cálculo. Então: **Metas não bloqueia execução e não
dimensiona ordem.** O `exec_bridge` fica exatamente como está, com as quatro
camadas da regra 3 e nada a mais. As duas integrações ficam desenhadas e não
implementadas:

- *Trava de execução* — recusar o plano quando o dia estourou o stop, ou acionar
  o KILL. Seria uma 5ª camada; entra quando você pedir.
- *Dimensionamento* — o `risk_pct`/`target_money` da tela de execução sair da
  meta ativa.

Alertas ficam para a **fase 4** do roadmap, que é onde o push já está previsto.

---

## 7. Página **Diário**

Notas indexadas por dia e por trade — o texto que explica por que o número foi
aquele.

- `backend/data/journal_<conta>.json`: `{"days": {"2026-08-20": {...}}, "trades": {"44120": {...}}}`
- Por dia: nota livre, humor/disciplina (1–5), tags.
- Por trade: setup, erro, tags — aberto a partir de qualquer linha do Reports.
- Tags viram filtro no Reports ("como eu vou nos dias marcados `apressado`").
- Sem upload de imagem na v1 (armazenamento e sincronização são um projeto à
  parte).

---

## 8. Página **Config**

Recolhe o que hoje está espalhado: contas MT5 (o `accounts.json`, em leitura +
formulário), tema, token, limites de staleness, e um **diagnóstico** — idade de
cada arquivo de estado, qual terminal serve `data` e qual serve `trade`,
`EXEC_ENABLED`, estado do kill switch. Hoje descobrir "por que o painel está
DESATUALIZADO" exige ir ao servidor; passa a ser uma tela.

Escrever `accounts.json` pelo app reusa `deploy/add_account.py` (escrita
atômica, backup) em vez de uma segunda implementação.

---

## 9. Backend — resumo das mudanças

### Módulos novos
```
backend/app/history.py         deals -> trades, cache, staleness
backend/app/reports.py         agregações (dia, cesta, par, hora, duração)
backend/app/goals.py           motor de regras + days_left/day_cap
backend/app/goals_presets.py   presets de mesa
backend/app/journal.py         CRUD das notas
```

### Rotas novas
```
GET    /api/history?range=&account=      trades normalizados
GET    /api/reports?range=&account=      KPIs + agregados prontos
GET    /api/goals                        desafios cadastrados
POST   /api/goals                        cria/edita um desafio
DELETE /api/goals/{id}
GET    /api/goals/state?id=&account=     avaliação do motor
GET    /api/goals/presets
GET    /api/journal?from=&to=&account=
POST   /api/journal
```

O WebSocket **não muda**: continua empurrando `{state, account, day}` para as
abas vivas. Reports/Metas/Diário são `fetch` sob demanda. Uma exceção pequena:
a faixa "hoje" da página Metas quer o P&L do dia em tempo real — ela deriva isso
do `day` que já vem no frame, sem rota nova.

### Persistência (tudo em `backend/data/`, fora do git)
```
challenges.json          desafios cadastrados
journal_<conta>.json     notas
equity_day_<conta>.json  (já existe)
kill_switch.json         (já existe)
```

### Testes (junto com o código, não depois)
```
test_history.py    pareamento in/out por position_id, deal órfão, JSON corrompido,
                   comissão nas duas pontas, deal de comissão avulso,
                   depósito/saque fora do resultado
test_reconcile.py  a identidade do §4.2: fecha, e acusa quando não fecha
test_reports.py    profit factor com zero perdas, max DD, win rate sem trades,
                   win rate que muda de sinal do bruto p/ o líquido
test_goals.py      days_left e day_cap contra a tabela do tracker atual;
                   dia negativo; fuso do dia; os três tipos de drawdown;
                   o dia de +$260 bruto que NÃO conta como válido (§4.3);
                   comissão declarada divergindo da cobrada (§4.4);
                   commission_sides = 1 vs 2
test_journal.py    CRUD e arquivo ausente
```

---

## 10. Regras invioláveis — conferência

| Regra | Situação |
|---|---|
| 1. Não alterar fórmula de indicador | Nada aqui toca indicador. O `AccountExport` é serviço, não indicador, e só lê `HistoryDeal*`. |
| 2. Fase 1 é só leitura | O histórico é `HistorySelect` puro. Nenhuma função de ordem entra. |
| 3. Quatro camadas na execução | Intocadas. Metas **não** mexe no `exec_bridge` na v1. |
| 4. Token fora do git | Sem mudança. |
| 5. Só o indicador escreve em `app_state/` | Mantida: `history_state.json` é escrito pelo MQL, o Python só lê. As escritas do app continuam em `backend/data/` e em `app_cmd/`. |

---

## 11. Ordem de entrega

Cada fase é testável sozinha e pode parar ali sem deixar o app quebrado.

**A — Shell** *(sem feature nova)*
Roteador, barra de abas, quebra do `app.js` em `core.js` + `live.js`, Trade e
Análise como abas, bump do `sw.js`. Ao fim: o app faz exatamente o que fazia
hoje, em duas abas. Se algo quebrou, quebrou aqui — é a fase de menor risco
para descobrir.

**B — Histórico e o líquido** *(sem UI)*
`HistoryJson` no `AccountExport.mq5` (todo tipo de deal, janela ilimitada,
regravação só quando muda), o conserto do `ClosedTodayJson` para enxergar
comissão e swap avulsos (§4.4), `history.py` com gross/cost/net/cash e a
conferência, `GET /api/history`, `backend/mock/history_state.json`,
`test_history.py` + `test_reconcile.py`, contrato no `CLAUDE.md`.

Esta fase é a que decide se o resto é confiável: sem o líquido certo, Reports e
Metas ficam bonitos e errados.

**C — Reports**
`reports.py` + `GET /api/reports` + `reports.js` + `charts.js`. Blocos na ordem
1→6; dá para parar depois do 3 e já ser útil.

**D — Metas**
`goals.py` + presets + rotas + `metas.js`. Começa pelo preset Oracle 50k, que é
o caso que existe hoje e é o teste de mesa do motor.

**E — Diário e Config**
As duas menores, por último.

---

## 12. Decidido — nada bloqueia a fase A

Todas as pendências foram respondidas:

| | |
|---|---|
| Janela do histórico | **Ilimitada** (`InpHistoryDays = 0`), com regravação só quando muda |
| Saques e depósitos | Separados em `cash`, fora de qualquer regra |
| Desafio encerrado | **Não** precisa sobreviver à conta — ledger fora de escopo |
| Valor da comissão | **Regra da mesa**, no `rules` do desafio e no preset (§4.4). O histórico confere, não estima |
| Conferência que não fecha | **Mostra os números com o aviso em destaque**, nunca esconde |

Fica um aviso operacional para quando a fase B rodar: a primeira leitura vai
dizer se a sua corretora lança comissão **junto do deal** ou **como deal
separado**. Se for separado, o painel Dia de hoje já está subestimando o custo
— e aí o conserto do §4.5 vale por si, antes mesmo de existir Reports.
