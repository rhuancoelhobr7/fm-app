# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/). Datas em Cuiabá.
Mudou algo relevante? Acrescente aqui (uma linha por mudança, agrupada).

## [Não lançado]

### Adicionado
- **Export das linhas do CSS em PNG, por período (`backend/app/css_export.py`, `main.py`, `frontend/live.js`, `index.html`, `styles.css`)**: botão **⤓ exportar** no card do CSS abre um painel com período (De/Até + atalhos 7d/30d/tudo), moedas e TFs (todos marcados por padrão; TF sem série sai riscado com o motivo). O backend lê o `css_state.json` da conta e grava `backend/exports/css_<de>_<até>_<hhmmss>/` com `todas.png` + um PNG por moeda em cada TF, mais `index.html` (galeria) e `meta.json`. Escala Y **por TF**, igual ao "Auto" do app (um spike no M5 não achata o H1); barras com `t=0` (o começo zerado de W1/MN) são descartadas como no `cutLeadingEmpty()`. A seleção de barras é por **intervalo coberto** (`[t, t+step)`), não por timestamp dentro da janela — a barra de 01/10 do MN cobre outubro inteiro e sumia quando o período começava no dia 13. O resumo do painel **lista** os TFs marcados (antes era só a contagem, e o chip ligado por padrão lia como "escolhido"), avisa quando a janela é curta demais para um TF (`MN 1 barra`) e há atalhos `todas/nenhuma`. A duração de cada barra vem da distância até a **próxima** barra (o passo mínimo da série subestimava o MN: com um mês de 28 dias, a barra de 31 dias "acabava" antes da hora e caía fora da janela) e o eixo X ganhou as duas **pontas** (antes uma janela de 21 dias num D1 saía com um único `11/26` perdido à esquerda); em janelas de menos de um dia as pontas levam a hora. No `todas`, o nome de cada moeda é escrito no **fim da própria linha** (com 8 cores cruzando a legenda de cima não bastava), e quando o TF só tem uma barra a imagem encolhe para um retrato com os valores rotulados em vez de uma tela vazia com pontos soltos. Cada imagem, o `meta.json` e a galeria dizem a janela que o TF **realmente** cobre (`clipped`) e o que não deu para gerar (`skipped`) — nunca um recorte silencioso. `Pillow` entra em `requirements.txt`; a renderização roda fora do event loop e `/exports` é servido estático (mesmo perímetro Tailscale). Bump do shell e Service Worker para `v92`.
- **Adaptação completa para Mesa Proprietária — Upcomers Oracle \$50k (`backend/app/goals_presets.py`, `goals.py`, `main.py`, `backend/data/challenges.json` e `frontend/`)**:
  - Modelagem fiel das regras oficiais da **Oracle \$50k**: Instant Funding, reset diário às `00:00 UTC`, limite diário de `4%` (`\$2.000`), **Dynamic Risk Shield™** trailing de `5%` (`\$2.500`) com trava permanente no saldo inicial (`\$50.000`) ao atingir `+5%` (`trailing_lock_initial`), perda máxima por trade de `2%` (`\$1.000`), `5` dias válidos (`≥ 0,5%` = `\$250`/dia), lucro mínimo de `1%` (`\$500`) para saque, regra de consistência (`< 20%` no melhor dia) e tetos escalonados de payout (`\$500` / `\$1.000` / `\$1.500`).
  - Inclusão do resumo `prop` ao vivo no WebSocket (`/ws`) e em `GET /api/reports`, alimentando o novo indicador `#tb-prop` na topbar, alertas no sino (consumo >= 75% do limite diário/Shield e trade aberto próximo de `-2%`), velocímetro de **DD Diário (4%)**, tanque líquido de **Risk Shield (5%)**, contador de **Dias Válidos** e bloqueio/aviso de risco `-2%` por perna na **Execução CESTA**.
  - **Reports**, **Metas** e **Análise**: banner de regras da mesa, KPIs hero referenciados ao saldo inicial (`\$50.000`), consistência de `20%`, colunas `Mesa`, `% Total` e `Moeda(s)` (cestas e pares operados por dia) na tabela diária, tetos de payout em Metas e opção para ocultar/exibir o painel **Orçamento ATR** (`#tog-atr`).
  - **Painel de Operações (`#card-day`)**: card **Desempenho da Semana** com gráfico em cápsulas por dia útil (`Seg`–`Sex`), resumo de trades/dias válidos da semana e cestas operadas na semana.
  - **Identidade visual / Ícone do App (`frontend/icon-192.png`, `icon-512.png`, `favicon.png`, `favicon.ico`)**: novo ícone da Frieren em fundo claro (`#f8f9fa`) com cantos arredondados transparentes (`22%` squircle anti-aliased) para favicon `.ico`/`.png`, manifesto PWA, barra lateral, tela de acesso e atalho Windows/Edge WebApp.
  - **Repaginação do modo Tela Cheia do CSS (`frontend/index.html`, `live.js`, `styles.css`)**: correção de contraste dos botões ativos no tema escuro (`--on-accent` / `--text`), borda única nos botões de Zoom/Margem, barra superior em linha única (`TF` + `Zoom Y` + controles), seletor de moedas/sessões em dock flutuante centralizado na lateral direita (`.fs-ccy-dock`), barra inferior enxuta só com o Replay centralizado, cor preta (`#000000`) adicionada ao dock de desenho (`#fs-draw-colors`), linha `+0.2` verde e `-0.2` vermelha em traço discreto (`4 3`, opacidade `0.38`), escala lateral minimalista (`±máx`) e scroll horizontal via roda do mouse sem barra vertical. Escala Y (`#fs-yzoom-tabs` / `#css-yzoom-tabs`) com novo modo fixo `±1.5`. Bump do shell e Service Worker para `v89`.

### Alterado
- **Nova UI Haulix Tactical Dark (`frontend/`)**: substituição completa da interface pelo visual Olive-Obsidian matte (`#0b0c0b` / `#141514`, acento lima `#d9ff52`, navegação ativa em pílula branca `#ffffff`). Inclui rail lateral compacto (desktop/tablet) e barra inferior (mobile), topbar de telemetria ao vivo, busca rápida (`⌘K`), central de alertas no sino, bento grid com *Quick Actions*, cartão inspetor com velocímetro radial (`radialGauge`) e tanque líquido (`tankGauge`), filas de posições/alertas e atividade recente, gráfico intraday em área índigo, gráficos em cápsula ciano (`barChart`), bússola de força dominante no CSS e bump do cache PWA para `v69`.

### Corrigido
- **CSS modo replay em timeframes superiores (W1, D1, MN)**: ao retroceder no replay (ex: 5 dias atrás no H1/H4), a barra 0 dos timeframes superiores em formação usava o fechamento do candle no MT5, que em barras ainda abertas reflete o preço ao vivo de hoje (fechamento atual) ou o fechamento futuro do período. A função GetBarHistoryToAnchor no indicador CurrencySlopeStrength_v2_35_EXP.mq5 agora reconstrói o Close, High e Low acumulados estritamente da abertura da barra até o instante exato do replay (nchor), eliminando vazamento futuro e permitindo análise retrospectiva fiel.
- **CSS em tela cheia (seletor de temas e cursor)**: removido o seletor redundante de temas em abas no cabeçalho da tela cheia, mantendo exclusivamente o seletor toggle/popover (botão 🎨) ao lado dos controles de zoom e shift. Corrigida a sobreposição de z-index do indicador flutuante do cursor (horário da barra e pontuações das moedas) que ficava oculto sob a camada de tela cheia, e ajustado o comportamento do cursor para exibir e manter as informações da barra ativa mesmo ao soltar o toque em dispositivos móveis ou mover o ponteiro. Bump do shell do app e Service Worker para 66.

### Alterado
- **CSS sem clamp artificial em ±0.98**: remoção do `Clamp(..., -(InpScaleMax-0.02), InpScaleMax-0.02)` no indicador `CurrencySlopeStrength_v2_35_EXP.mq5` (`NormVal`, `ComputePairVals` e `FillPar`), permitindo que as linhas e os valores de força ultrapassem ±0.98 livremente em movimentos fortes sem achatamento artificial. No frontend (`live.js`), a escala vertical do gráfico agora se expande dinamicamente caso qualquer valor ou histórico supere `scale_max` (1.0), mantendo a visualização dos picos completa e sem cortes. Bump de cache do Service Worker para `v57`.

### Adicionado
- **Execução: alvo baseado no preço de abertura dos pares (`tp_mode=open`)**: novo modo no seletor de Alvo (`Orçamento`, `Abertura`, `Manual`).
  O stop loss é posicionado próximo de onde o preço abriu (abertura D1 ou W1) com folga configurável em pips (`open_offset`, com atalhos de 0, 2, 5, 10 e 15p e slider contínuo de -50 a 200p).
  A distância da entrada até o stop define a amplitude de cada perna, e o Take Profit é dimensionado multiplicando essa amplitude pelo RR escolhido (1x para 1:1, 2x para 2:1, etc.).
  O lote se ajusta proporcionalmente à amplitude garantindo o risco total exato da cesta (ou meta em dinheiro).
  Pares que estiverem contra a abertura ou com stop inferior a 5 pips são excluídos com segurança da execução.
  Requer `OrderBridge.mq5` **v1.14+**. Bump do shell e Service Worker para `v67`.
- **Temas de cores no app e seletor no modo tela cheia do CSS**: novos temas de tons profundos (Azul Midnight, Laranja Sunset, Esmeralda Matrix, Roxo Ametista, Grafite Escuro e Claro). No modo **tela cheia do gráfico CSS**, um novo botão/popover de paleta (`🎨`) permite escolher e alternar instantaneamente entre os tons de cor diretamente sobre o gráfico, com iluminação ambiente e alta legibilidade das linhas de moeda. Também disponível na toolbar inline do CSS e na aba Config com amostras de cor. Bump de cache do Service Worker para `v61`.
- **Zoom vertical no modo tela cheia do CSS (`↕ 1.0` / `↕ Auto`)**: novo botão na barra de controles que permite alternar instantaneamente entre a visão de perto (`±1.0`, idêntica à visualização clássica com a box e exaustão bem ampliadas, como quando era com clamp) e a visão geral (`Auto`, que expande o eixo vertical para acomodar picos destravados como ±2.5 sem cortes). Também disponível na toolbar do card inline.
- **Seletores de moedas agrupados por sessão de mercado**: tanto na legenda/filtro da tela cheia do CSS quanto no seletor de moedas da execução de ordens, as 8 moedas agora são organizadas nos três grandes grupos de sessão: **Tóquio** (`JPY`, `AUD`, `NZD`), **Londres** (`EUR`, `GBP`, `CHF`) e **Nova York** (`USD`, `CAD`). Na tela cheia, clicar no título da sessão isola instantaneamente todas as moedas daquele mercado (ou volta todas se já isolado).
- **Opção de ordem com Stop Loss mas sem Take Profit (`use_tp=False`).**
  Permite enviar ordens a mercado com Stop Loss protegido (dimensionado pela
  distância de referência ATR/RR), mas sem Take Profit automático (`tp=0.0`),
  deixando a saída no lucro livre para ser fechada manualmente na mão.
- **Orçamento ATR com mais de 100% (até 500%).** O seletor de `% do orçamento`
  agora aceita valores superiores a 100% (faixa de 1 a 500%), com presets
  rápidos de 50%, 75%, 100%, 150% e 200%, e slider contínuo até 300%. O stop
  e o lote se ajustam proporcionalmente ao novo alvo.
- **Isolamento de pares na execução de ordens.** Nova grade de seleção de pares
  específicos da moeda escolhida. Com 1 toque em qualquer par, ele é ISOLADO
  (os demais são desativados); toque no isolado volta todos os pares, e novos
  toques permitem compor qualquer subconjunto (ex.: operar apenas NZDUSD e NZDJPY).
  O lote e o risco da cesta são recalculados divididos igualmente apenas entre os
  pares isolados. Botão "todos" reseta a seleção para a cesta completa.
- **Meta de lucro por calendário, para a conta de corretora** (objetivo "Meta
  de lucro", ao lado dos dois de mesa). Não são regras que reprovam: é um
  **alvo** (100k) e um **horizonte** (2 meses), e o app divide isso em meta do
  dia, da semana e do mês, com um calendário de segunda a sexta mostrando cada
  pregão — o que rendeu, se bateu a cota do dia, e quanto os dias que faltam
  precisam render. O alvo pode ser lucro acumulado **ou** o saldo que a conta
  tem que alcançar, e o ritmo pode ser dinheiro fixo por dia **ou** percentual
  do saldo (composto — é o que faz alvo grande sair de conta pequena).
  O prazo aparece nas duas leituras, porque uma esconde a outra: **Meta do
  dia** é o plano (alvo ÷ horizonte) e **Falta por dia** é a realidade (o que
  sobra ÷ os dias que sobram) — atrasou, a segunda sobe. Período fechado é
  cobrado pela cota inteira; o que está em curso, só pelo que já passou dele,
  senão a semana de segunda-feira nasceria reprovada. As travas de perda
  continuam disponíveis e opcionais: perder demais é ruim na corretora também.
- **Metas por conta.** A aba mostra os desafios da conta selecionada no topo:
  duas mesas (a prop na conta de execução, a corretora na outra) são dois
  desafios com regras diferentes, e antes os dois apareciam juntos em qualquer
  conta. Desafio sem conta amarrada continua seguindo a conta ativa — quem só
  tem uma conta nunca preencheu esse campo e não pode perder a tela — e agora
  se anuncia ("segue a conta ativa") quando há mais de uma. O que fica
  amarrado a uma conta que sumiu do `accounts.json` **não desaparece**:
  aparece em todas, marcado, porque senão não haveria tela por onde reamarrar.

### Modificado
- **Aba Análise dedicada exclusivamente ao CSS:** removidos os cards do IFM e do
  Orçamento (ATR) da aba de análise. O card do CSS agora cobre todo o espaço da
  aba (largura e altura totais, sem restrições de coluna estreita ou max-width de 1180px).

### Corrigido
- **Desafio sem conta amarrada era avaliado na PRIMEIRA conta configurada**, e
  não na ativa, que é o que o formulário promete. Com uma conta só dá no
  mesmo; com duas, o desafio da mesa passava a ser medido pelo histórico da
  outra conta sem nada na tela dizendo isso.
- **Trocar de conta com a aba aberta deixava a tela da conta anterior.** As
  páginas que não vivem do WebSocket (Metas, Reports, Diário, Config) só
  buscam dados no `enter()`, e a troca de conta só limpava o cache delas: o
  seletor dizia Hantec e a tela continuava mostrando a mesa, até você sair da
  aba e voltar. Agora o `switchAccount` re-entra na aba ativa.
- **Terminal novo morria com "a criacao do prefixo FALHOU (wineboot saiu com
  0)"** — a mensagem se contradizendo sozinha. O `wineboot` volta 0 com a
  criação do prefixo ainda rolando em segundo plano, e o `wineserver -w` que
  deveria segurar não segura quando o binário não está no PATH (o erro dele é
  engolido de propósito): o teste do `system.reg` rodava cedo demais e reprovava
  prefixo que ficaria pronto segundos depois. Agora o script **espera** (até
  `FM_PREFIX_TIMEOUT`, 90s), e a falha de verdade diz qual peça faltou e lembra
  que disco cheio derruba a criação no meio sem erro nenhum. Falha com código
  do `wineboot` ≠ 0 continua com a mensagem de sempre (inclusive o OOM).
- **O anel da consistência mostrava 189% onde a linha de baixo dizia 37,8%.**
  O miolo desenhava o CONSUMO do limite (37,8 ÷ 20 = 189%) numa regra que já é
  medida em percentual — percentual de percentual, lido como contradição em
  cima do próprio valor. Agora regra com `unit: "pct"` escreve no miolo o
  número dela mesma (37,8%); quem grita a quebra continua sendo o anel cheio em
  vermelho. Regra em dinheiro segue mostrando o consumo, que lá é a leitura
  natural.
- **No fim de semana todo horário do app andava junto com o relógio parado do
  broker.** O fuso saía de `ts` (TimeCurrent), que é a hora do ÚLTIMO TICK:
  com o mercado fechado ele congela enquanto o relógio do PC continua. O erro
  cresce hora a hora — num domingo de manhã já eram ~40h, e o gráfico do CSS
  carimbava a abertura do dia 16h adiantada (o 17:00 da semana virava 09:00).
  O exporter passou a mandar `ts_srv` (TimeTradeServer, a hora do servidor
  CALCULADA pelo relógio do PC, que anda com o mercado fechado) e o fuso agora
  sai de `ts_srv − ts_gmt`, no app e no backend. **Precisa recompilar os
  `.mq5`** para o conserto ser exato; sem recompilar, uma faixa de sanidade
  passou a recusar amostra absurda e segurar o último deslocamento bom (que o
  app guarda entre sessões), então o gráfico para de embaralhar sozinho.
  O mesmo `ts` congelado desalinhava o corte do dia em Reports/Metas.
- **Reports e Metas cortavam o dia em lugares diferentes.** O Metas fatia o
  dia no `tz_offset_h` do desafio (o fuso em que a MESA conta); o Reports caía
  num zero fixo, porque o front nunca mandava `?tz=`. Mesmo dinheiro,
  meia-noite em outro lugar: **o total fechava certinho e nenhuma linha da
  tabela batia** — melhor dia diferente, contagem de dias diferente, e o
  Reports discordando da mesa enquanto o Metas concordava.
  Agora, sem `?tz=` explícito, o Reports segue o desafio da conta. Sem desafio
  cadastrado, segue UTC, como sempre fez.
- **A tela passou a dizer em que calendário aqueles dias foram somados**
  ("o dia corta à meia-noite de UTC−3, o do seu desafio"). Sem isso não havia
  como perceber o problema olhando: dois números certos, cada um no seu
  calendário, sem nada explicando a diferença.
- Coberto por três testes. O que importa mostra POR QUE a meia-noite não é
  detalhe: dois trades às 22h e 01h UTC viram dois dias (melhor = 100) ou um
  só (melhor = 140) conforme o corte, com o **mesmo total** nos dois casos —
  que é justamente o que faz o defeito passar despercebido.

### Adicionado
- **Somar a corretora de execução virou um comando só.** O terminal que já roda
  continua entregando os indicadores e a conta da corretora entra só pra
  executar ordem: `deploy/mt5-add-account.sh corretora "Corretora X" --role
  trade --data-from main` monta o terminal E registra a conta, que já aparece
  no seletor do topo depois do `restart fm-app`. Antes o `--role trade` era
  metade de conta e não gravava nada: sobrava rodar o `add_account.py` na mão,
  com dois ids na cabeça (o do terminal e o da conta). O espelho é
  `--role data --trade-from <id>`; passar o `--*-from` no papel errado é erro,
  porque apontaria a conta pro terminal que o script acabou de montar.
- **`--data-dir`/`--trade-dir` aceitam o id de uma conta que já está no
  `accounts.json`**, resolvendo a pasta do PAPEL pedido (`data_dir`/`trade_dir`,
  ou o `files_dir` de quem faz os dois). Só o `--discover` resolvia id, e ele
  enxerga apenas prefixo Wine no lugar padrão — numa VPS, ou com o prefixo em
  outro disco, "os dados continuam vindo da `main`" não tinha como ser dito.
- **A nota do pior trade agora diz QUAL foi**: par, dia e a repartição bruto +
  custo ("pior trade -414,23 (EURJPY 19/08, bruto -380,00 + custo -34,23)").
  O líquido de um trade não é o número da coluna de lucro do MT5 — comissão,
  swap e taxa já entraram —, então bater o olho na plataforma e não encontrar
  aquela perda é o esperado. Sem a repartição, um número certo e um bug têm
  exatamente a mesma cara.
- **A consistência estourada diz o que a resolve.** No começo do desafio ela
  aparece sempre vermelha (o primeiro dia bom é 100% do total) e a tela só
  dizia "melhor dia 311,64". Agora diz a partir de qual acumulado aquele mesmo
  dia passa a caber ("cabe quando o total chegar a 1.558,20") — o que conserta
  é o total crescer, não parar de operar.

### Corrigido
- **"Custo" queria dizer duas coisas diferentes na mesma tela.** O `cost` do
  KPI somava o custo das pernas **mais** o lançamento avulso, enquanto `gross`
  e `net` eram só dos trades. Resultado: `bruto + custo` não dava o `net` —
  dava o `net_total` — e três campos com cara de trio (bruto, custo, líquido)
  não fechavam entre si. Na tela isso aparecia assim: o tile "Líquido" dizia
  `+249,05` com `bruto +261,40 · custo -12,35` (que fecha), mas o tile "Por
  trade" ao lado saía de OUTRO líquido (253,25, o dos trades, sem o avulso) —
  quem dividisse 249,05 por 13 não achava os 19,48 mostrados.
  Agora a identidade é uma só em todo o backend: **`net = gross + cost +
  loose`**, com `cost` = custo das pernas e `loose` = avulso. Vale para
  `reports.kpis()`, `reports.by_day()` e `history.totals()`, que antes usavam
  duas convenções.
- **O subtítulo do "Líquido" passou a explicar o número grande**: mostra as
  três parcelas (`bruto · custo · avulso`), que somam exatamente o valor
  exibido — dá para conferir de cabeça. E "Por trade" agora diz `sem avulso`,
  porque a expectativa roda no líquido dos trades: custo avulso não tem
  "acerto" nem se divide por operação.
- Reports e Metas foram conferidos número a número com os mesmos dados
  (lucro total, melhor dia, resultado de hoje, soma da tabela de dias): batem.
  O invariante ficou coberto por teste, no KPI e em cada linha de dia.

### Corrigido
- **O anel de uma meta estourada se disfarçava de "100%".** A fração que o
  backend manda tem teto de 1 porque é ela que DESENHA o arco — e um arco não
  passa da volta inteira. Só que a tela escrevia o número do meio do anel a
  partir dessa mesma fração: um melhor-dia em 37,8% de um limite de 20% —
  quase o dobro — aparecia como **100%** bem em cima de um valor dizendo
  "37,8% de 20,0%". Dois números para o mesmo fato, discordando, e o pior
  deles subestimando a quebra justo no medidor que devia gritar. Agora vão os
  dois: `frac` (com teto, desenha) e `frac_raw` (sem teto, é o que se lê) —
  o anel do exemplo passa a dizer 189%. Vale para todo medidor, inclusive os
  de progresso, onde 3,5× o lucro mínimo agora lê 352% em vez de 100%.
  Coberto por dois testes, um deles fixando o contrato entre os dois campos
  (`frac == min(1, max(0, frac_raw))`) em vários cenários.

### Alterado
- **Slider nos campos numéricos da execução** (% do orçamento, risco, ganho
  alvo e o alvo manual em pips): dá pra segurar e arrastar em vez de digitar
  ou caçar a pastilha certa. É `<input type="range">`, não um arrastar feito à
  mão — vem com toque, teclado e leitor de tela de graça, o que num PWA de
  iPhone é o que interessa. O campo e os atalhos continuam onde estavam.
  - O **risco** deixou de ser quatro pastilhas fixas e virou faixa contínua, e
    o teto dela é o **`max_risk_pct` do backend**, não um número chutado no
    front: o backend clampa em silêncio, e uma barra que passasse do teto
    mentiria. Atalho acima do teto some pelo mesmo motivo. Como o campo agora
    é livre, ele passou a ser validado antes de sair para o `/api/exec/plan`.
  - O **ganho em dinheiro** usa escala **logarítmica**: numa régua linear os
    valores que se usa de verdade (100, 300, 1000) ficariam todos no primeiro
    pixel da barra. O meio da barra é 1000. O teto da BARRA é 100 mil (o campo
    aceita até 1.000.000, o limite do backend) — com o limite lá em cima,
    metade do curso caía numa faixa que ninguém arrasta.
  - O valor arrastado é arredondado num passo que acompanha a ordem de
    grandeza (5 em 5 perto de 100, 500 em 500 perto de 100 mil), senão o log
    devolveria 317,4.
- As setinhas do `<input type=number>` saíram: comiam ~15px da caixa (e
  "1000000" saía cortado) para oferecer um passo de 1 que ninguém usa.

### Corrigido
- **O app tinha parado de rolar na tela larga.** Um `align-items: start` que
  sobrou na regra base da `.page` (de um experimento de grade que foi
  removido) vazava para o layout de colunas: sem `stretch`, a `.col` passava a
  ter a altura do CONTEÚDO, o `overflow-y: auto` dela nunca chegava a cortar
  nada e — com o `body` em `overflow: hidden` — tudo que passava da dobra
  ficava inalcançável. O `stretch` agora está explícito e comentado na regra,
  e os três regimes de rolagem foram conferidos um a um.
- **A barra de abas ia parar embaixo do cabeçalho** depois que ela passou a
  morar dentro da `.side`: `backdrop-filter` cria bloco de contenção para
  descendente `position: fixed`, então a barra deixava de se ancorar na
  janela. No celular o vidro passou para a `.side-top`; no desktop ele fica na
  `.side` mesmo (lá a barra é estática).

### Alterado
- **A navegação virou BARRA LATERAL** a partir de 860px: marca, controles
  (tema, config, conta, conexão) e as cinco seções empilhados à esquerda, com
  traço em gradiente marcando onde você está. No celular nada muda — barra de
  cima e abas no pé, onde o polegar alcança. É a mesma marcação nos dois
  casos, virada só por CSS, e os itens continuam saindo do `PAGES`.
- Duas viradas de largura agora, no lugar de uma: **860px** a cromagem vai
  para a lateral e quem rola é o `main`; **1180px** o conteúdo se parte em
  duas colunas com rolagem própria (antes as colunas entravam junto com a
  lateral e cada uma ficava mais estreita que um telefone).
- **Painel de execução repaginado**: cada linha ganhou ícone, a moeda virou
  uma grade de oito chips com a bolinha na cor que ela já tem no CSS e no IFM,
  e o botão LIGADO passou a ser pintado pela semântica — comprar em verde,
  vender e SEM SL em vermelho — em vez do azul do app. Num painel que manda
  ordem, a cor do que está selecionado é informação. Entrou também uma faixa
  de resumo no topo do card, repetindo em uma linha o que os nove seletores
  dizem espalhados. **O fluxo não mudou**: dry-run → confirmação → execute, e
  as quatro travas da regra 3 seguem onde estavam.

### Alterado
- **UI nova em todo o app** — vidro, gradiente e movimento, sem trocar uma
  linha de estrutura: o `styles.css` foi reescrito mantendo cada nome de
  classe, então o HTML e os `render*` do front continuam os mesmos. O que
  mudou de verdade:
  - **Fundo vivo**: duas auroras em `body::before/::after` que derivam por
    `transform` (composto pela GPU, não repinta nada por cima).
  - **Vidro onde ele é barato**: `backdrop-filter` só na cromagem FIXA
    (topbar, barra de abas, tela cheia, leitura do cursor, gate). Os cards
    simulam o efeito com fundo translúcido em gradiente + fio de luz na borda
    (máscara de 1px) + sombra — blur de verdade num painel que repinta a cada
    tick do WebSocket custaria caro no iPhone e não leria melhor.
  - **Gradiente com função**: marca, aba ativa, pastilha de TF ligada, botão
    primário e a barrinha antes de cada título. O botão que MANDA ORDEM
    continua sendo o único vermelho cheio.
  - **Animação contida**: entrada escalonada dos cards na troca de aba, pulso
    no "ao vivo", piscada no DESATUALIZADO, `:active` nos botões. Nada que
    redesenha a cada tick anima na entrada (reiniciaria a cada segundo), e um
    `prefers-reduced-motion` no fim do arquivo desliga tudo, aurora inclusive.
  - Gráficos ganharam degradê (área da curva, barras) por `<defs>` com id
    único e `stop-color` em token — repinta na troca de tema como antes.

### Corrigido
- **Espaço vazio sobrando na tela larga**, em quatro frentes:
  - As duas colunas de verdade começam em **900px** (era 1040): entre os dois
    o app era uma tira de 720px no meio de uma janela de mil e pouco.
  - Grades de tile (`.rp-tiles`, `.mt-cards`, `.mt-gauges`) viraram
    **flex-wrap**: no `grid auto-fit` a última linha ficava pela metade — 3
    tiles e um vão do tamanho de 4 —, no flex quem sobrou estica e fecha.
  - `barChart` passou a aceitar a largura do container: quatro dias no período
    desenhavam quatro barrinhas de 26px encostadas à esquerda. Agora a barra
    engorda (teto de 72px) e o grupo fica centrado.
  - Heatmap dia×hora estica para a largura do card em vez de virar uma
    tirinha no canto.
- **Rótulo cortado e linha quebrada em coluna estreita**: os tiles da conta
  passaram a decidir 2×2 ou 4×1 por **container query** (a largura do CARD,
  não a da janela) — "Margem livre" não vira mais reticências; a linha de
  posição deixa os PREÇOS encolherem antes do símbolo (par de JPY empurrava o
  volume pra segunda linha); o seletor de TF quebra pra linha própria quando
  não cabe ao lado do título (antes o título quebrava em três linhas e as
  últimas abas saíam do card); e a barra horizontal do Diário não deixa mais a
  etiqueta longa passar por baixo da barra.
- **Na tela cheia do gráfico**, a legenda flutuante caía em cima dos rótulos
  do eixo: cada trecho ganhou pastilha de fundo.

### Corrigido
- **`accounts.json` fora do formato canônico**: além da lista de objetos, agora
  valem `{"accounts": [...]}`, uma conta solta `{"id": ...}` e o mapa
  `{"id": {...}}` — escrever à mão convida a essas variações e nenhuma é
  ambígua. O backend e o `deploy/add_account.py` aceitam exatamente o mesmo
  conjunto (`test_accounts_format` compara os dois: se um aceitasse a mais, o
  script gravaria arquivo que o app não lê). Quando é lixo mesmo, o erro passa
  a dizer **o que ele achou** (tipo do topo, chaves, começo do arquivo) em vez
  de só "ilegível".
- **Backend caía calado pra conta única** quando o `accounts.json` não lia: o
  app abria "funcionando", com a conta errada, sem nada explicando. Agora
  avisa no log do serviço (uma vez por erro, que `get_accounts()` roda a cada
  request).

### Corrigido
- **A data de início do desafio descartava dias em silêncio.** O formulário
  vinha com **hoje** preenchido, e cadastrar um desafio que já está em
  andamento — o caso normal — jogava fora todos os dias anteriores, dias
  válidos já conquistados inclusive. O campo agora nasce **vazio** (= conta o
  histórico inteiro) e quem quiser cortar põe a data.
- **E o corte, quando existe, se anuncia.** Um dia sumir da contagem sem
  explicação é indistinguível de bug — mandou caçar fuso quando a causa era a
  data de início. A tela agora diz quantos dias ficaram fora, quanto somam e
  desde quando, com o caminho para corrigir.

### Corrigido
- **O app instalado podia nunca pegar a versão nova.** O deploy roda no
  servidor a cada 2 min, mas num PWA instalado o service worker guarda o
  shell e o navegador só procura versão nova quando **navega** — e abrir pelo
  ícone é retomar, não navegar. Dava para o backend estar atualizado e a tela
  seguir na versão antiga por tempo indefinido. Agora o app pergunta por
  versão nova ao abrir e a cada volta pro primeiro plano (trava de 1 min para
  não pedir a cada troca de aba), e recarrega sozinho quando a nova assume.

### Adicionado
- **Versão no Config**: o commit que o backend está rodando e o cache que
  ESTE aparelho carregou, lado a lado. Se o backend está novo e o aparelho
  não, o problema é o cache do PWA e não o deploy — que era exatamente a
  dúvida sem resposta antes.

### Corrigido
- **O dia era o do broker, não o da mesa — e isso comia dia válido.** O
  timestamp do deal vem no relógio do **servidor MT5** (UTC+2/+3), e o app
  tratava como se fosse UTC. Com servidor UTC+3, tudo que fechava entre 21h e
  24h UTC caía no dia seguinte: um dia de +290 virava 200 num dia e 90 no
  outro, e **os dois reprovavam** a régua de 0,5%. Era literalmente "tenho 3
  dias válidos e o app conta 2".
  - O backend agora descobre o offset do servidor: exato quando o exporter
    manda `ts_gmt` (`TimeGMT`, novo no `SE_Head`), estimado por `ts − mtime`
    do `account_state.json` quando não — o que faz o conserto valer **sem
    recompilar o MQL**.
  - `tz_offset_h` do desafio passa a significar o fuso em que a **mesa** conta
    o dia (0 = UTC, que é o que o preset da Oracle sempre disse).
- **`hoje` era calculado em outro relógio** que os trades: `time.time()` (UTC
  real) contra timestamps de servidor. Agora cada um usa a régua certa.
- **O custo avulso nunca chegou ao caminho real.** `_read_account_file` não
  repassava `costs_today`, então o conserto do líquido do dia (fase B)
  funcionava só em `MOCK=1` — em produção o dia seguia otimista.

### Adicionado
- **"Por que este dia não contou"**: cada dia reprovado traz o motivo
  (`líquido X < mínimo Y`, `dia negativo`, `sem régua no desafio`), listado
  abaixo do gráfico. "NÃO CONTA" sozinho fazia adivinhar entre três causas com
  conserto diferente.
- **Fuso do servidor no Config**, ao lado das outras linhas de diagnóstico —
  é a causa mais provável de divergência com o painel da mesa.

### Adicionado
- **Toda meta virou medidor.** O checklist de texto da aba Metas deu lugar a
  uma grade de anéis — um por regra, com o número embaixo. **Dias válidos usa
  anel SEGMENTADO** (5 fatias, as cumpridas preenchidas): são unidades
  contáveis, e um arco liso diria "40%" onde a pergunta é "faltam 3". As
  fatias também são *slots*, não linha do tempo — o que casa com a regra real
  (ver abaixo).
  - Dois sentidos opostos, e o backend manda qual é: **progresso** (encher é
    bom — lucro, dias) e **consumo** (encher é ruim — drawdown, consistência,
    prazo; cheio = estourou). Adivinhar pelo id no front quebraria na primeira
    regra nova.
  - Cor nunca sozinha: todo medidor traz ✓/○, rótulo e valor.

### Corrigido
- **Dia válido não precisa ser consecutivo — a projeção assumia que sim.** A
  contagem sempre esteve certa, mas a data de saque saía de `hoje + k dias de
  pregão seguidos`, como se cada pregão fosse render um dia válido. Agora ela
  usa o **ritmo real** medido do histórico: 2 dias válidos em 10 de pregão
  faltando 3 não dá 3 pregões, dá ~15. A tela mostra qual ritmo está sendo
  usado, e diz quando ainda não há histórico para medir.
- **Meta em andamento aparecia como violação.** "2 de 5 dias válidos" saía
  vermelho, que lê como "você quebrou" onde o certo é "ainda não terminou" — e
  esse é o estado normal do desafio. Vermelho agora é só trava estourada.
- **Medidores de drawdown mostravam folga contra um alvo de "0,00".** Número
  certo, leitura sem sentido. Passaram a mostrar consumo (`161,55 de 500,00`),
  igual às outras regras de consumo; a folga, que é o número de operar,
  continua na faixa "hoje".
- **`-0,00` de perda** num dia que fechou no azul (zero negativo do Python), e
  limite de perda por trade exibido como `−41,28 de −200,00` — comparar sinais
  em vez de tamanhos. Vira magnitude, com o valor com sinal na nota.
- **A nota escondia o número que quebrava a regra** justamente quando ela
  quebrava: "um trade sozinho passou do limite" sem dizer qual.

### Corrigido
- **Preset da Upcomers Oracle estava com o drawdown errado.** Eu tinha posto
  8% estático; a mesa usa **5% trailing** (o "Dynamic Risk Shield": o piso
  nasce 5% abaixo do saldo inicial e sobe junto com o pico de equity). A
  diferença não é cosmética — no trailing, **um dia bom aperta a folga do dia
  seguinte**, o contrário do que a intuição diz. Faltava também a regra de
  **2% por trade**, que é quebra dura. Números conferidos contra a
  documentação pública da mesa (agosto/2026).
- **Notas do checklist saíam em formato inglês** ("9,750.95") no meio de uma
  tela que escreve "9.750,95" em todo o resto.

### Adicionado
- **Regra de perda máxima por trade** (`max_trade_loss_pct`) no motor de
  Metas. A régua é **por posição, não por dia**: numa cesta de 7 pernas o dia
  inteiro pode caber no limite diário com uma perna sozinha estourando — e é
  ela que quebra a conta. Entra no status `violado` como as outras quebras
  duras.
- **Aviso de saldo inicial descasado**: o preset traz 50k preenchido, e
  apontado para uma conta de outro tamanho o drawdown acusava quebra que não
  existe. Agora o desafio fica com status **"conferir saldo"** e um banner
  explicando — em vez de mandar fechar posição por um problema de cadastro.
- **Piso do trailing avisa que é estimado**: o app não enxerga o pico
  intradiário de dias já fechados, então a folga erra para o lado **otimista**.
  Isso agora aparece na linha da regra, porque errar otimista numa trava de
  risco é o lado perigoso.
- Na tabela de dias do desafio, a coluna **"conta?"** subiu para logo depois do
  resultado: ela é a régua do desafio e estava escondida atrás da rolagem
  horizontal no celular.

### Adicionado
- **Aba Diário e tela de Config** (fase E do `ECOSSISTEMA.md` — o ecossistema
  fecha aqui).
  - **Diário**: nota por dia com etiquetas e duas escalas de 1 a 5 (humor e
    disciplina, que são coisas diferentes — dia lucrativo com disciplina 2 é um
    dia ruim que deu certo). O que faz a página valer é o bloco **por
    etiqueta**: o app soma o resultado dos dias marcados, e aí dá pra ver
    quanto custa operar apressado em vez de só lembrar que custa. Dia com nota
    e sem trade também aparece — "não operei porque…" é informação.
  - **Config** na engrenagem da topbar, fora da barra de abas (cinco abas é o
    que cabe no polegar). Traz o **diagnóstico** que faltava: idade de cada
    estado com o limite ao lado, qual terminal serve os dados e qual serve as
    ordens, histórico lido, execução e kill switch — por conta. Descobrir por
    que um painel diz DESATUALIZADO deixa de exigir entrar no servidor.
  - Contas seguem sendo editadas pela linha de comando: caminho errado derruba
    a leitura inteira, e o formulário só faria sentido com o app na mesma
    máquina.

### Corrigido
- **Etiqueta a partir de valor não-texto**: um `null` vindo do cliente virava a
  marca `none` e aparecia somando dias na tela. Só texto vira etiqueta agora.

### Adicionado
- **Aba Metas** (fase D do `ECOSSISTEMA.md`): cadastre o desafio da mesa com as
  regras dela e o app passa a dizer **o que fazer hoje** — meta do dia, teto do
  dia, stop sugerido, folga do drawdown diário e total, quantos dias faltam e a
  data provável do saque. Com os números reais do histórico, não digitados.
  - **Regra é dado, não código**: mesa nova é um formulário. Vem com presets
    (Upcomers Oracle, dois passos 8%/5%, conta financiada com trailing,
    em branco) que preenchem os campos e continuam editáveis.
  - **O teto do dia** é o número que evita o erro clássico: o dia bom demais
    que empurra o saque para longe. E ele é *alcançável* — o limite da regra é
    aberto, então o app devolve o maior centavo que ainda passa, em vez de um
    valor que reprova justamente quando você o acerta.
  - **`min_trading_days` e `1/consistência` são independentes.** Na Oracle os
    dois dão 5 por coincidência, e o tracker original usava a mesma constante
    nas duas contas — uma mesa com 10 dias mínimos e limite de 25% daria
    resposta errada.
  - **Drawdown com três bases**: estático, trailing e trailing no fim do dia.
    No trailing o piso sobe com o pico e nunca desce, então **um dia bom aperta
    a folga do dia seguinte** — a tela mostra o piso em dinheiro. A folga do
    dia já inclui o flutuante das posições abertas, porque a mesa mede equity
    e não espera você fechar.
  - **Progresso conta regras cumpridas, não lucro**: dobrar o alvo com dias
    válidos faltando mostrava 100% na primeira versão, e não libera saque
    nenhum.
- **Aba Reports** (fase C do `ECOSSISTEMA.md`): a estatística do que já foi
  operado, com seletor de período (7d · 30d · 90d · 1a · tudo). Onze números no
  topo (líquido, acerto, profit factor, expectativa, média de ganho e perda,
  melhor e pior trade, maior sequência, drawdown, recovery, duração), curva de
  saldo, resultado por dia, **por cesta**, por par e direção, mapa de
  dia-da-semana × hora e faixas de duração.
  - **Tudo no líquido**: um trade de +$0,40 de bruto com $0,60 de comissão é
    perdedor, e contá-lo como ganho inflaria o acerto justamente nas operações
    que menos valem a pena. O bruto aparece ao lado, para dar pra ver o quanto
    o custo come.
  - **Por cesta é o bloco que mesa nenhuma tem**: (moeda, direção) agrupada por
    dia, que é o ciclo real da estratégia. Par isolado é só o detalhe.
  - Se a conferência do saldo não fechar, a página **avisa em vermelho** antes
    de qualquer número: estatística incompleta é dita, não escondida.
  - `frontend/charts.js` novo: linha, barras com sinal, barras comparativas e
    heatmap — SVG puro, cor só por token (repinta na troca de tema sem
    re-render).
- **Histórico e o líquido** (fase B do `ECOSSISTEMA.md`): o app enxergava só o
  dia corrente. Agora o `AccountExport` escreve também `history_state.json` —
  **todo** tipo de deal (não só compra/venda), com entrada **e** saída,
  `position_id`, e as quatro pontas do dinheiro (profit, comissão, swap, taxa)
  cruas e separadas. Janela **ilimitada** por padrão, e o arquivo só é
  regravado quando a história muda (dirty check por total + último ticket),
  então histórico parado não custa escrita nenhuma.
- **`backend/app/history.py`**: deals viram **trades** pareados por posição,
  com `gross`/`cost`/`net` separados, duração e pips. Três baldes e todo deal
  cai em um: trades, `cash` (depósito/saque — mexem no saldo sem ser
  resultado) e `loose` (custo avulso). Rota `GET /api/history` com recorte por
  período. Tipo de deal que o app não conhece continua **somando no dinheiro**,
  senão a conferência abaixo acusaria uma diferença que é nossa.
- **Conferência do saldo**: a soma de todo deal tem que dar o saldo da conta
  (com histórico completo o depósito inicial é um deal, então não precisa de
  "saldo inicial"). Quando não fecha, tem cobrança que o app não está lendo —
  e a tela vai dizer isso em vez de mostrar estatística errada com confiança.

### Corrigido
- **O painel Dia subestimava o custo.** O `ClosedTodayJson` descartava deal sem
  símbolo e deal que não é BUY/SELL — que é exatamente como várias corretoras
  lançam comissão e swap. Se a sua faz assim, o total do dia estava otimista
  desde sempre. Agora esses lançamentos vêm em `costs_today` e o painel mostra
  **Custos avulsos** e **Líquido do dia** abaixo dos fechados; `closed_total`
  segue sendo só os trades, pra continuar batendo com as linhas da tela.

### Adicionado
- **App com abas** (fase A do `ECOSSISTEMA.md`): o one-page virou **Trade**
  (conta, dia, execução) e **Análise** (CSS, IFM, ATR), com barra de abas fixa
  embaixo no celular e uma linha sob a topbar no desktop. Rotas por hash
  (`#/trade`, `#/analise`), que sobrevivem a refresh e funcionam offline.
  Nenhuma funcionalidade nova: o app faz exatamente o que fazia, em duas abas.
  - **De quebra, menos trabalho por frame**: o `render()` só chama o `update()`
    da aba ativa, então o gráfico de 500 barras e a tabela de métricas param de
    ser refeitos a cada tick do WS enquanto você olha o painel de conta.
  - `app.js` (1.185 linhas) virou `core.js` (shell + roteador) e `live.js`
    (painéis + execução). Continuam `<script>` clássicos, sem bundler — aba
    nova se registra em `PAGES` e a barra de abas se monta sozinha.
  - No desktop cada aba mantém as duas colunas com rolagem independente
    (Trade: conta+dia | execução; Análise: CSS | IFM+ATR), então tela larga
    não volta a ser uma tira estreita no meio.
- **Projeto do ecossistema** (`docs/ECOSSISTEMA.md`): o plano de virar o
  one-page em app com abas — Trade, Análise, **Reports** (estatística
  histórica) e **Metas** (desafios de mesa proprietária), mais Diário e
  Config. Define o roteador por hash, a quebra do `app.js`, o
  `history_state.json` novo do `AccountExport`, os módulos `history`/
  `reports`/`goals`/`journal` do backend e a ordem de entrega em 5 fases.
  Ainda é só projeto: nenhum código de feature entrou.
- **Projeto: a comissão é regra da mesa** (§4.4 do `ECOSSISTEMA.md`): o valor
  vem do regulamento do desafio (a Upcomers publica), não de estimativa em
  cima do histórico — então `commission_per_lot` e `commission_sides` moram no
  `rules` do desafio e já vêm no preset, e a meta bruta está certa desde o
  primeiro trade de uma conta nova. A medição do histórico não sumiu: virou
  **conferência** do valor declarado, e a tela avisa quando a mesa cobra
  diferente do que publicou.
- **Projeto: bruto × líquido** (§4 do `ECOSSISTEMA.md`): o P&L bruto do MT5 não
  é o P&L da conta, e é o da conta que a mesa conta. O app passa a separar
  `gross`/`cost`/`net`/`cash`, roda **toda** regra de mesa no líquido, e ganha
  uma conferência que confronta a soma dos deals com o saldo real em vez de
  mostrar estatística errada com confiança. Achado no caminho: o
  `ClosedTodayJson` descarta deal sem símbolo e deal que não é BUY/SELL — se a
  corretora lança comissão como deal separado, **o painel Dia já subestima o
  custo hoje**. Conserto previsto na fase B.
- **Cada coluna rola sozinha no desktop**: a roda do mouse sobre os
  indicadores move só os indicadores; sobre conta/dia/execução, só aquela
  coluna. A página em si deixa de rolar (o cabeçalho fica sempre visível) e
  `overscroll-behavior: contain` impede que chegar no fim de uma coluna
  arraste a outra. No celular continua tudo numa rolagem só.
- **Layout de duas colunas no desktop** (a partir de 1040px): o app era uma
  coluna de 720px no meio de qualquer tela, com margem sobrando dos dois lados.
  Agora conta/dia/execução ficam à esquerda e CSS/IFM/ATR à direita — duas
  colunas independentes (flex, não grid: linha de grid casa a altura dos dois
  cards e os painéis, que mudam de tamanho a cada render, abririam buracos).
  No celular nada muda: as `.col` do `index.html` viram `display: contents` e a
  ordem dos cards é a de sempre. O gráfico do CSS passou a usar a largura do
  card (antes parava nos 540px de piso e sobrava card vazio), e se redesenha
  quando a janela muda de tamanho.
- **Alvo em dinheiro no lugar do risco%** (`Lote: por ganho $`): em vez de
  "arrisque 1% da conta", dá pra dizer "quero buscar 300" — o lote de cada
  perna vira o que rende `300 ÷ pares` se o TP bater, e o risco passa a ser
  consequência (`alvo/RR`). O teto `max_risk_pct` continua mandando: se o
  ganho pedido implicar risco acima dele, **o alvo** é reduzido até caber
  (o plano avisa, `target_capped`). O plano agora mostra também o ganho —
  total e por perna (`target_total`/`tp_money`) — nos dois modos.
  Pede **OrderBridge v1.12+** (recompilar e re-anexar); com EA velho o app
  bloqueia a execução em vez de mandar uma cesta de outro tamanho.
- **Dados num terminal, ordens em outro** (`data_dir`/`trade_dir` no
  `accounts.json`). Uma conta do app deixa de ser "um terminal" e passa a ser
  **dois papéis**: `Account.data` (de onde vêm css/ifm/atr) e `Account.trade`
  (de onde vêm conta/posições/dia e pra onde vão as ordens e o kill switch).
  Serve pra ler os indicadores no broker com histórico bom e operar na
  corretora onde o dinheiro está. `files_dir` sozinho continua valendo: um
  terminal fazendo os dois papéis.
  **Porém:** o alvo do modo *Orçamento* é calculado pelo EA **no terminal de
  execução**, então ele pode não bater com o painel ATR (que é do terminal de
  dados) quando os dois brokers têm históricos bem diferentes. Alvo *Manual*
  não depende do orçamento.
- **`mt5-add-account.sh --role data|trade|both`**: cada papel recebe só os
  `.mq5` que usa (dados = os 3 `_EXP`; execução = `AccountExport` +
  `OrderBridge`) e as instruções de GUI mudam junto. Um terminal `data`/`trade`
  é metade de uma conta, então ele não entra sozinho no `accounts.json`: quem
  cria a conta é `add_account.py <id> <label> --data-dir A --trade-dir B` (os
  dois aceitam id do `--discover`, prefixo Wine ou a pasta `app_state`).
- **`deploy/mt5-add-account.sh`**: monta um terminal MT5 a mais num comando —
  prefixo Wine próprio, instalação do MT5, cópia **e compilação** dos `.mq5`
  do repo, registro no `accounts.json` e autostart (desktop ou systemd,
  detectando headless). Sobra só o que é GUI: logar na corretora e anexar os
  `_EXP`/`AccountExport`. É assim que se faz multi-conta (§3b): N terminais em
  paralelo, troca instantânea no app, sem reaquecer nada.
- **`deploy/add_account.py --discover`**: varre os prefixos Wine da máquina
  atrás de terminais MT5 **já instalados**, diz de qual conta cada um está
  exportando (lendo o `account_state.json`) e, com `--write`, registra todos no
  `accounts.json`. É o caminho pra apontar o app pra terminais que já existem
  sem caçar caminho na mão. A escrita é atômica, com backup `.bak`, e recusa
  mexer em id existente sem `--force`.

### Removido
- **Todo o sistema de trocar a conta DENTRO do terminal** (relogin): o módulo
  `mt5_switch.py`, as rotas `/api/mt5/switch*`, o botão no card Conta, os
  campos `wine_prefix`/`login`/`server`/`password`/`password_env` do
  `accounts.json`, as settings `SWITCH_*`, o `/config:` no `mt5-launch.sh`, o
  `xdotool` no `vps-setup.sh` e a §3c do setup. Multi-conta agora é só o §3b —
  um terminal por conta, rodando em paralelo. Com isso somem também a guarda
  de conta vizinha e a trava de execução que existiam só porque duas contas
  podiam dividir um `app_cmd/`: cada conta tem o seu de novo.
  **No seu `accounts.json`, as senhas e os campos de login viraram letra
  morta** — o backend os ignora (podem ser apagados do arquivo).

### Corrigido
- **A suíte de testes falhava na máquina de produção**: com um
  `backend/accounts.json` real no disco, 13 casos quebravam (assumiam a conta
  única `main` de `MT5_FILES_DIR`). Uma fixture autouse no `conftest.py` isola
  o arquivo — os testes não leem mais a configuração da máquina.

### Segurança
- **Trava G8 na EXECUÇÃO** (`OrderBridge.mq5`). O filtro G8 já existia nas
  cestas e na exposição do backend, mas o EA — que é quem manda a ordem —
  só filtrava ao montar (`BuildPairs`), e por `CURRENCY_BASE/PROFIT`. Novo
  `IsFxG8()` exige par G8 x G8 **e** `SYMBOL_TRADE_CALC_MODE` de forex, e
  agora governa os quatro caminhos: `BuildPairs`, `OpenPairsOfCcy` (um
  BTCJPY aberto consumia cota de JPY e podia barrar cesta legítima),
  `DoClose` e — trava final — `DoExecute`, que revalida **cada perna** logo
  antes da ordem e recusa o plano inteiro se qualquer uma falhar. Do lado
  Python, `plan()` recusa plano cujo `legs` traga símbolo não-G8 (checagem
  cruzada: as duas bases são separadas e o `.ex5` em uso pode ser mais
  velho que o código). **Recompilar/re-anexar o EA.**

### Corrigido
- **CSS: comprimento da série oscilando (800 → 600 → 300 e de volta)**. O
  `SE_MaxSeries` corta o N pelo **menor** histórico entre os 28 pares, e o
  `SE_Preload` desistia de um par assim que ele reportava
  `SERIES_SYNCHRONIZED` — que só diz que o *carregado* bate com o servidor,
  não que o terminal tenha as ~940 barras do alvo. Resultado: pares ficavam
  parados na profundidade que já tinham, e um único par raso derrubava a
  série inteira; o número pulava conforme o MT5 carregava e descartava
  timeseries de fundo. Com `InpBars=300` isso não aparecia (o teto era o
  próprio `InpBars`, quase sempre abaixo da profundidade real) — subir pra
  800 só expôs o problema. Agora o pré-carregador para por **profundidade**
  atingida; pra TF que o broker não cobre (MN/W1) para por **platô**
  (sincronizado e sem crescer por ~20s); e se o terminal descartar a
  timeseries, o par **re-aquece** sozinho. Nenhuma fórmula tocada — só
  quando o histórico é pedido.
- **CSS: diagnóstico do comprimento no log**. `SE_LogN` imprime
  `CSS export H4: serie = 800 barras (teto: EURNZD com 914 barras)` **a cada
  mudança** do N (não a cada export). Antes não havia como saber qual par
  estava segurando a série.

### Alterado
- **CSS: 800 barras no gráfico** (era 300 no MT5 e 500 no app). `InpBars`
  300 → 800 e `SE_HIST` 500 → 800 — os dois **andam juntos**, porque
  `N = min(InpBars, SE_HIST, profundidade real do TF)`; subir só um não muda
  nada. O `SE_MaxSeries` segue encolhendo o N nos TFs em que o broker não tem
  800 + ~112 de aquecimento (MN/W1), então lá continua vindo o que existe.
  Custo: o `css_state.json` tem tamanho fixo em `SE_HIST` e passa de ~250 KB
  para ~400 KB por escrita (a cada 2s) — no fio o WS comprime (permessage-
  deflate, ligado por padrão no uvicorn) e fica em ~75 KB. O pré-carregamento
  passa a pedir ~940 barras/par/TF, então a primeira sincronia depois de
  recompilar demora mais. **`InpBars` é input**: gráfico já aberto mantém o 300
  salvo no template — trocar nas propriedades do indicador ou re-anexar.

### Adicionado
- **Modo claro** (o app só tinha o escuro). Botão no topo cicla
  **auto → claro → escuro**; "auto" segue o sistema (e não grava nada, então
  continua acompanhando o iOS quando ele vira à noite), os outros dois ficam em
  `localStorage.fm_theme`. O tema é resolvido num script inline no `<head>`,
  antes da 1ª pintura — abrir no claro não pisca escuro. O `styles.css` agora é
  todo por token (`--bg`, `--card`, `--glass`, `--tint-*`, `--met-*`, …): o
  escuro segue no `:root` (**nada mudou** nele) e o claro só sobrescreve os
  tokens em `[data-theme="light"]`. As cores das moedas viraram tokens
  (`--c-USD`…) com jogo próprio no claro — os tons neon do escuro (prata do
  CHF, ouro do AUD) sumiam no branco; o `app.js` referencia `var(--c-XXX)`,
  que vale dentro do SVG, então trocar de tema repinta o gráfico na hora.
  `theme-color` acompanha o tema (barra do Safari). Em PWA instalada no iOS a
  status bar é fixada no launch (`black-translucent`, texto branco), então o
  tema claro pinta uma faixa escura só sob o recorte pra ela não sumir.
- **Execução: % do orçamento como alvo** (`tp_pct`, linha "% ORÇ." no card de
  execução; atalhos 25/50/75/100 + campo livre 1..100). Com `tp_mode=atr` o TP
  passa a ser `saldo do orçamento × tp_pct/100` em cada par — dá pra buscar um
  alvo mais curto (mais chance de ser atingido) sem trocar pro alvo manual em
  pips, que ignora o orçamento. **Não reduz o risco**: o SL continua em
  alvo/RR, então ele encolhe na mesma proporção e o lote sobe junto — o risco%
  da cesta é exatamente o mesmo, muda só a distância até o alvo. O plano mostra
  `TP 30p de 60p` por perna e a % no cabeçalho/confirmação. Pares cujo alvo
  encurtado ficaria abaixo de 1 pip saem como "alvo curto demais". Precisa do
  `OrderBridge` **v1.11+** (o app detecta EA velho pelo `tp_pct` do plano e
  bloqueia a execução, igual já fazia com o alvo manual/sem SL).

### Corrigido
- **ATR: símbolo mal declarado pelo broker passava como par G8** (a causa real
  do BTC no painel). Confiar em `CURRENCY_BASE/PROFIT` não basta: CFD de cripto
  costuma ser declarado com a moeda de **margem** no lugar da base — um
  `BTCJPY` declarado `USD/JPY` passa por qualquer filtro que só leia a
  declaração. E como o `BuildAll28` deduplica por par de moedas, o impostor
  ainda podia **tomar a vaga** do USDJPY de verdade. Agora `IsG8Pair` cruza as
  duas informações: as moedas declaradas têm que estar as duas no nome do
  símbolo (só letras, maiúsculas — sufixo/prefixo de broker continua ok), e o
  descarte sai no log com o motivo. Vale nos dois caminhos (auto e manual).

### Adicionado
- **ATR: marcador de build no log**. `OnInit` imprime `ATR_Orcamento v1.1
  (filtro G8) em <símbolo>: N pares -> ...`. O repo não é copiado pro MT5 pelo
  `update.sh` (ele só avisa), então "o painel ainda mostra X" era ambíguo:
  podia ser `.ex5` velho ou símbolo que passou no filtro. Agora o log de
  Experts responde — e a linha aparece **uma vez por instância**, o que também
  denuncia o indicador anexado em mais de um gráfico (todos escrevem o mesmo
  `atr_state.json`; o último a rodar ganha).

### Corrigido
- **ATR: BTC (ou ouro) no painel de orçamento**. A auto-detecção dos 28 pares
  já filtrava por `CURRENCY_BASE/PROFIT`, mas ela só roda com `InpSymbols`
  **vazio** — e o default *antigo* do indicador era uma lista manual. Gráfico
  com inputs salvos de antes continua entrando pelo caminho manual, onde nada
  era filtrado e `InpIncludeChart` ainda empurrava o símbolo do gráfico pro
  topo: num gráfico de BTCUSD, BTC aparecia no painel e no `atr_state.json`
  (com "orçamento" calculado, que não significa nada fora de par de cesta).
  Agora `IsG8Pair()` filtra os dois caminhos (lista manual e símbolo do
  gráfico); se a lista manual inteira cair fora, o indicador volta pro auto.
  Nenhuma fórmula muda — só quais símbolos entram na lista.
- **Cripto/metal virava "par" no backend**: `day.pair_currencies` só exigia 6
  letras, então `BTCUSD`/`XAUUSD` passavam como par FX — apareciam como cesta
  **BTC**/**XAU** no painel do dia e ainda somavam o P&L na cesta USD pela
  outra ponta. Pior: `exec_bridge.open_pairs_of_ccy` usava o mesmo split cego,
  e uma posição de BTC contava como par de USD no `max_open_pairs_per_ccy` —
  a camada (c) da regra 3 podia bloquear uma cesta USD legítima por causa de um
  trade de cripto. Agora as duas pontas têm que ser G8 (`CCY8` em `day.py`,
  mesma regra do `BuildAll28`/`BuildPairs` no MQL); `exec_bridge` importa daí
  em vez de manter a própria lista. Os exportadores (CSS/IFM/ATR) e o montador
  do EA já filtravam por `CURRENCY_BASE/PROFIT` — nenhum deles muda.

### Adicionado
- **Ordens sem stop loss e alvo manual em pips** (card Execução): duas linhas
  novas nos seletores — **Alvo** (`Orçamento` = saldo do ATR, como era, ou
  `Manual` + um campo em pips, com atalhos 20/30/50/100) e **Stop** (`SL alvo/RR`
  ou `SEM SL`). No modo manual todos os pares da cesta usam o mesmo alvo e a
  linha `TF orç.` some (o orçamento não é consultado); sem SL as ordens vão com
  `sl=0` e o lote continua dimensionado pela distância de referência alvo/RR —
  o "risco" do plano vira só referência, então o plano mostra o selo `SEM SL`,
  o aviso de perda sem trava e a execução pede uma **confirmação extra**.
  Protocolo: campos `sl`, `tp_mode` e `tp_pips` no `order_request.txt`
  (`exec_bridge.plan` valida; `DoPlan` no `OrderBridge.mq5` monta). As 4 camadas
  da regra 3 seguem intactas (dry-run, kill switch, exposição, confirmação).
- **Deploy em VPS (Linux headless)**: o MT5 é gráfico e a VPS não tem monitor —
  agora existe um **display virtual** (`deploy/fm-xvfb.service` +
  `xvfb-launch.sh`, Xvfb `:99` com openbox) onde os terminais rodam
  (`deploy/mt5-headless@.service`, um por conta/prefixo Wine, todos no mesmo
  display). Para mexer no MT5 na mão (logar, anexar os `_EXP`, iniciar o
  AccountExport), `deploy/fm-x11vnc.service` sobe um VNC **só em 127.0.0.1**,
  acessado por túnel SSH e desligado depois. `deploy/vps-setup.sh` faz o
  bootstrap idempotente (pacotes, linger, venv, `.env` com token aleatório,
  serviços `--user`). Passo-a-passo em `docs/vps.md`. Nada muda no backend/app:
  segue MT5 escrevendo os JSONs e o FastAPI lendo, exposto só via Tailscale.

### Alterado
- **Caminhos do deploy deixaram de ser fixos**: `deploy/update.sh` descobre o
  repo pela própria localização (em vez de assumir `~/Documentos/fm-app`) e
  `fm-app.service` usa `%h` no lugar do home hardcoded — o mesmo repo instala
  em `~/fm-app` na VPS sem editar nada. `mt5-launch.sh` aceita `FM_DISPLAY`
  (usado só quando não há sessão gráfica; no desktop não muda nada).

### Corrigido
- **MENSAL (e qualquer TF alto) sem gráfico no CSS**: cada ponto da série custa
  **~112 barras de aquecimento** (ATR 100 + deslocamento 10 + TMA/LWMA), e o
  `PairSlopes` **descarta o par inteiro** que não cobre `N + aquecimento`. Com
  `N = InpBars = 300`, o MN exigia **412 barras mensais** (34 anos) de *cada* um
  dos 28 pares — nenhum broker entrega isso, então **todo par caía fora**
  (`good=0`), a série saía zerada e o app não desenhava nada no MN (o painel de
  valores continuava certo, porque ele pede só 1 barra + aquecimento). Agora
  `SE_ComputeSeries` mede a profundidade real do TF (`SE_MaxSeries`, via
  `SERIES_BARS_COUNT`) e **encolhe o N até caber no par mais curto**: o conjunto
  de pares fica completo e idêntico em todas as barras da série (a garantia que
  fez o export usar o `PairSlopes`) e **nenhuma fórmula muda** — só o
  comprimento do recorte. O eixo do tempo passou a sair de um par que cobre a
  série, não do primeiro da lista. **Recompilar e re-anexar.**
- **Gráfico CSS "vazio" desenhado como 500 linhas retas no zero**: sem nenhuma
  barra válida o front agora mostra *"sem histórico suficiente no `<TF>`"* (vale
  também enquanto o MT5 baixa o histórico daquele TF).
- **Linha de período meia barra à direita** (parecia "atrasada" vs MT5): a linha
  era desenhada em cima do **ponto** da primeira barra do período (o centro da
  barra), enquanto o MT5 desenha o separador na **borda** entre a última barra do
  período anterior e a primeira do novo. Agora o app usa a borda — o ponto médio
  entre as duas barras — alinhando com o MT5.
- **Linhas do app divergindo do gráfico do MT5**: o export tinha uma **réplica
  inline** do `PairSlopes` que, ao contrário do gráfico, **aceitava par com
  histórico parcial**. Resultado: o conjunto de pares mudava **barra a barra**,
  mas a média seguia dividindo por `cnt[c]` cheio → barras antigas achatadas e
  com degraus que o MT5 não tem. Agora o `SE_ComputeSeries` chama o **próprio
  `PairSlopes`** (uma vez por par — ele já devolve os N slopes numa passada), e o
  `N` passou a ser o mesmo `InpBars` do gráfico: fórmula, critério de descarte de
  par e agregação ficam **idênticos ao gráfico por construção**. Verificado
  numericamente contra a agregação do MT5: erro passou de **0,275** (6/8 moedas
  batendo) para **0,000000 nas 8**. `SE_Preload` também pedia profundidade de
  menos, deixando pares curtos (e portanto descartados) — corrigido.
  **Recompilar e re-anexar.**
- **Linhas de período do gráfico CSS (H4/H1/M30/M15…)**: agora marcam de fato a
  **abertura de mercado**. Três causas do desalinhamento: (1) candles de
  **domingo** — em broker que os entrega, aparecia uma linha "domingo" *e* outra
  na segunda, esta caindo horas **depois** da abertura real da semana; agora
  domingo conta como o pregão de segunda (`addSundayToMonday`, igual ao MT5), uma
  linha só, na abertura; (2) **reabertura após pausa** (fim de semana, feriado)
  não era garantida — agora toda barra depois de um **gap** ganha linha; (3) o
  rótulo usava a data do **servidor** enquanto o cursor/legenda mostram o horário
  local, então a linha dizia um dia e o cursor outro — o rótulo passou a usar o
  mesmo fuso (`dSrv`), com **hora** quando há espaço (`dd/mm HH:MM`), e rótulos
  que colidiriam são omitidos. D1/W1 (mês) e MN (ano) seguem inalterados.

### Alterado
- **Tela cheia do CSS no MOBILE**: expandindo o painel pelo toggle, o TF+moedas
  agora abre numa **linha própria abaixo** (largura toda) em vez de dividir a
  faixa de cima com os controles — na tela estreita cabiam ~3 TFs espremidos,
  agora aparecem os 8. Escopado a toque (`@media (hover: none)`); **no PC nada
  muda** (segue tudo numa linha). O gráfico é remedido ao alternar o painel, já
  que a faixa muda de altura.

### Corrigido
- **CSS 1 barra atrasado no modo live**: o export usava a última barra FECHADA
  (kShift=1), enquanto o painel do MT5 mostra a barra VIVA (kShift=0) — então o
  app ficava sempre uma barra atrás (em H4/D1, dado velho por horas). Novo input
  `InpExportLive` (padrão **true** = viva) no `CurrencySlopeStrength_v2_35_EXP.mq5`:
  o valor atual e o ponto mais novo do gráfico passam a ser a barra em formação
  (igual ao MT5); histórico e direção seguem em barras fechadas (estáveis).
  `false` volta ao comportamento anterior sem recompilar. **Recompilar/re-anexar.**

### Alterado
- **Layout da tela cheia do CSS**: os controles não sobrepõem mais o gráfico —
  agora é uma coluna com **faixa em cima** (toggle + TF + moedas + escala/margem/
  cursor/girar/fechar) e **faixa embaixo** (replay), e o **gráfico no meio** ocupa
  o espaço restante. Faixas enxutas (~47px topo, ~38px base); o corpo TF+moedas
  rola na horizontal quando não cabe (ou minimiza pelo toggle). O gráfico girável
  virou um `#chart-fs-inner` dentro do `stage` (área do meio); `fsDims` passa a
  medir o stage, não a janela.

### Adicionado
- **Replay do gráfico CSS (estilo MT5)**: controles `« ‹ LIVE › »` (inline e tela
  cheia) congelam a tela num instante passado — as linhas são truncadas no
  playhead (com marcador vertical dourado, feito a VLINE do MT5), o painel de
  moedas (valores/gauges/setas) reflete **aquela barra**, e a data/hora do
  instante aparece. `«`/`»` pulam 10 barras, `‹`/`›` 1; `LIVE` volta ao vivo. A
  âncora é o timestamp (congela mesmo com barras novas chegando); o chart segue o
  playhead (auto-scroll).
- **Cursor respeita o isolamento**: com moedas isoladas (tela cheia), o crosshair
  põe a bolinha e lista na leitura **só as moedas destacadas**.
- **Cursor (crosshair) no gráfico CSS**: botão ✛ (inline e tela cheia) liga um
  cursor que, ao passar/arrastar o dedo/mouse, mostra uma linha vertical na barra
  + pontos em cada moeda e uma **leitura fixa** com a **data/hora daquele ponto**
  (formato por TF: intraday = data+hora, D1/W1 = data, MN = mês/ano) e os valores
  das 8 moedas ordenados. Funciona inline e na tela cheia (inclusive girada — o
  mapeamento usa o `getScreenCTM` do SVG). Estado persiste em `localStorage`.
- **Linhas ±0.5 pontilhadas** no gráfico CSS (nível de exaustão, espelha o
  `InpExtLevel`/`InpShowExt` do indicador).
- **CSS (indicador) — pré-carregador de histórico** (`SE_Preload`): dispara/checa
  o download do MT5 pros 28 pares nos TFs usados (linhas + M5/M15/M30 + painel),
  no `OnInit` e a cada timer, resolvendo o "carregamento preguiçoso" que fazia o
  **MN (e TFs altos) não popularem** quando o gráfico estava noutro TF (moedas
  sumindo). Self-limiting (pula o que já sincronizou); **não toca em fórmula**.
  Requer **recompilar e re-anexar** no MT5.
- **Auto-start dos terminais MT5 (multi-conta)**: `deploy/mt5-launch.sh` sobe um
  terminal num prefixo Wine próprio (`/portable`); `deploy/mt5-autostart.desktop.example`
  (autostart do desktop, recomendado pra quem loga na mão) e
  `deploy/mt5-terminal@.service` (systemd `--user`, com auto-reinício) fazem cada
  conta subir sozinha no login. Assim, com os terminais sempre no ar, **trocar de
  conta vira 100% no app** — sem abrir MT5 na mão. Passo-a-passo em `setup.md` §3b.

### Alterado
- **CSS v2.35 — núcleo de cálculo trocado** pela fórmula ORIGINAL do CSS (Paul
  Geirnaerdt / MT4): `atr=ATR(100)[shift+10]/10` (True Range, média SIMPLES,
  estilo iATR do MT4, calculado na mão), `tma=LWMA(21)[shift]`,
  `prev=(LWMA(21)[shift+1]*231 + close*20)/251`, `slope=(tma-prev)/atr` —
  **sem** dividir pelo preço (numerador e denominador já em unidades de preço).
  `InpScale` passa a 1.00 (a box 0.20 já é a do original). `InpIgnoreFuture=true`
  (LWMA anti-repaint) por padrão; `false` volta à TMA centrada da v2.34. Indicador
  renomeado p/ `CurrencySlopeStrength_v2_35_EXP.mq5`; **recompilar e re-anexar**
  no MT5. Formato do `css_state.json` INALTERADO — só os números mudam. Os patches
  `SE_` foram re-portados: o `SE_ComputeSeries` (histórico das linhas) agora
  replica o `PairSlopes` do v2.35 (mesma fórmula do painel), tolerando TF alto
  sem histórico completo. Replay/painel/matriz/alertas/dpeso: inalterados.
- **Cor de loss neutra**: valores de P&L negativos (conta, posições, cestas,
  total do dia, fechados) agora aparecem em **cinza neutro** (`--dim`) em vez de
  vermelho; ganhos continuam verdes. Força do CSS e ATR seguem vermelho/verde
  (ali a cor indica direção/força, não perda).

### Adicionado
- **Tela cheia do CSS**: painel no canto ESQUERDO (horizontal, igual aos demais
  controles) com **troca de timeframe** (sem sair da tela cheia) e **isolamento
  de moedas** (espelha o `gHide`/RESET do indicador MT5 — 1 toque isola a moeda,
  toque na isolada volta todas, e nas demais alterna a linha no subconjunto). O
  painel tem **toggle pra minimizar** (persistido); o corpo abre abaixo da faixa
  de controles, sem colidir com margem/escala/girar/fechar. O corpo fica sempre
  em **uma linha horizontal** (TFs + moedas lado a lado, com divisória) e rola
  na horizontal quando falta largura, então fica horizontal tanto no PC quanto
  no celular deitado (antes empilhava em telas estreitas). O filtro de
  isolamento é exclusivo da tela cheia (não altera o card inline) e persiste em
  `localStorage`.
- **Multi-conta**: seletor no topo do app pra alternar entre contas MT5 ao vivo
  (cada conta = um terminal/broker próprio, exportando pra sua pasta). Backend
  aceita `?account=id` em rotas/WS; ordens vão pra pasta da conta selecionada;
  kill switch continua global. Config em `backend/accounts.json`
  (`accounts.example.json`); sem ele, roda em conta única de `MT5_FILES_DIR`.
- Separadores do gráfico CSS por **dia operacional** (broker/servidor), como no
  MT5 — no H1 e TFs menores marcam o fechamento/abertura do mercado.
- `docs/ARCHITECTURE.md`: mapa do projeto ("pra mudar X, mexa em Y") e este
  changelog, para navegar sem varrer o repo.

## 2026-07-23

### Corrigido
- Atualização frenética do app: WS empurrava a cada tick e o valor do CSS
  balança (TMA centrada). Agora `render` é agrupado (≤1/s) e cada painel só
  redesenha quando o **conteúdo visível** dele muda (CSS 2/s → 0,11/s).

### Alterado
- **Fuso de Cuiabá** (UTC-4): app converte timestamps do servidor via
  `srvShift = ts - ts_local` do payload (à prova de DST do broker).
- **ATR**: auto-descobre os 28 pares das 8 moedas; TF padrão **D1** (era W1).
- **CSS sem dependência do TF do gráfico**: no export ao vivo cada TF usa a
  própria barra atual (`gExportLive`), sem ancorar no `_Period` (era bug: TFs
  menores que o do gráfico ficavam presos no passado).
- Plotagem do CSS: **160 → 500 barras** por TF; front corta barras vazias no início.
- Freshness: WS empurra na hora que o arquivo muda (era fixo 2s); exporters
  mais rápidos (IFM 60→10s, CSS/ATR 5→2s, conta 2→1s).

### Adicionado
- Gráfico CSS: **escala horizontal** (zoom px/barra), **margem à direita**
  (chart shift do MT5), **tela cheia** (rotação landscape no retrato).
- Zoom da página (viewport) desabilitado (`user-scalable=no`).

## 2026-07-22

### Adicionado
- **Fase 3 — Execução de cesta**: EA `OrderBridge` executa; backend orquestra
  via `app_cmd/`. Montador: moeda+direção → pares; TP = pips do orçamento ATR,
  SL = TP/RR, risco% ÷ pares. Travas: dry-run, kill switch persistido,
  exposição por moeda, confirmação no app.
- **Deploy**: backend como serviço systemd; Tailscale HTTPS (Serve); PWA no
  celular; auto-deploy (timer/Task Scheduler puxa do GitHub a cada 2 min).
- **Conta no Linux**: serviço MQL5 `AccountExport` (substitui a lib Python
  só-Windows) → `account_state.json`.
- Linhas do CSS (hist) e painel **MÉTRICAS-Z** completo do IFM; M5/M15/M30 nos
  exports de CSS e IFM; gráfico CSS navegável.
- **Fase 2 — Conta rica**: fechados do dia, P&L por cesta (moeda,direção),
  equity intraday (`/api/day`).
- **Fase 1 — Painéis read-only**: exporters MQL5 (`SE_Export*`), backend
  FastAPI (API+WS+estático), PWA vanilla. Modo `MOCK=1` para dev sem MT5.
- Docs de setup (Windows/Linux + Android/iPhone) e primeiro repo no GitHub (privado).
