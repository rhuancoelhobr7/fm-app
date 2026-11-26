# Documentação Técnica — `ATR_Orcamento_EXP.mq5`

> **Versão:** 2.0  
> **Arquivo-fonte:** [`ATR_Orcamento_EXP.mq5`](../ATR_Orcamento_EXP.mq5)  
> **Dependência:** [`StateExport.mqh`](../../Include/StateExport.mqh)  
> **Tipo:** Indicador MT5 (`#property indicator_chart_window`, `indicator_plots 0`) — Camada 4 da pilha operacional.

---

## 1. Visão Geral

O **ATR_Orcamento_EXP** é um painel analítico sobreposto ao gráfico do MetaTrader 5 que mede o **orçamento de movimento** (*budget*) de pares de moedas e quanto desse orçamento já foi consumido na sessão ou barra atual.

O objetivo operacional é responder, em tempo real, a três perguntas para cada par monitorado:
1. **Quanto o par costuma andar** nesta janela/período (`Orcam%`)?
2. **Quanto já andou** até agora (`Andou%` e deslocamento direcional `Net%`)?
3. **Quanto ainda resta de espaço realista** para novos alvos (`Saldo%` e `Pips`) e qual o nível de saturação (`Status`)?

Além de desenhar a tabela no gráfico, o indicador exporta o estado completo para `MQL5/Files/app_state/atr_state.json` para consumo pelo backend/app.

---

## 2. Seleção e Descoberta de Símbolos (Pares G8)

O indicador trabalha exclusivamente com pares formados pelas **8 moedas principais (G8)**:
`USD`, `EUR`, `GBP`, `JPY`, `CHF`, `CAD`, `AUD`, `NZD` (`CCY8_ATR`).

### Validação (`IsG8Pair`)
Um símbolo é aceito apenas se:
1. `SYMBOL_CURRENCY_BASE` e `SYMBOL_CURRENCY_PROFIT` forem diferentes e ambos pertencerem ao conjunto G8.
2. As letras do nome do símbolo em maiúsculas (`SymAlpha`, ex.: `"eurusd.pro"` $\rightarrow$ `"EURUSDPRO"`) contiverem tanto a moeda base quanto a moeda de cotação. Isso evita falsos positivos como CFDs cuja moeda de margem seja uma moeda G8.

### Construção da Lista (`BuildSymbols` / `BuildAll28`)
- **`InpSymbols` vazio (padrão):** varre todos os símbolos disponíveis no broker (`SymbolsTotal(false)`), valida com `IsG8Pair`, evita duplicatas de pares equivalentes usando uma chave única `bi*8 + qi` (ou `qi*8 + bi`), habilita no Market Watch (`SymbolSelect(sym, true)`) e monta até os **28 pares** do G8.
- **`InpSymbols` preenchido:** faz o *parse* da lista separada por vírgulas (`SplitCsv`). Se `InpIncludeChart = true` e o símbolo do gráfico atual for um par G8 válido, ele é inserido no **topo da lista** (posição `0`), caso já não esteja nela. Se nenhum símbolo da lista manual for válido, o indicador faz *fallback* automático para `BuildAll28()`.

---

## 3. Modos de Cálculo do Orçamento

O comportamento principal é controlado por `InpUseSession`, alternando entre **Modo Sessão Horária** (`true`) e **Modo Clássico / Barra Inteira** (`false`).

### 3.1. Modo Sessão Horária (`InpUseSession = true`) — `ComputeBudgetSession`

Constrói sessões intradiárias personalizadas no fuso horário do usuário, agregando candles do timeframe `InpSessTF` (padrão `PERIOD_H1`).

#### Conversão de Fuso Horário
- **`ResolveBrokerUtcOffset()`:** se `InpBrokerUtcOffset != 99`, usa o valor fixo limitado entre `-12` e `+14`. Se `99` (automático), calcula `(TimeCurrent() - TimeGMT()) / 3600` arredondado, mantendo o último deslocamento válido em `static int lastValidOffset` (padrão `2`) caso a diferença exceda 14h.
- **`ToUserTime(srvTime, brokerUtc)`:** converte o horário do servidor para o horário do usuário somando `(InpUserUtcOffset - brokerUtc) * 3600` segundos.

#### Máquina de Estados da Sessão (`ENUM_SESS_STATE` / `GetSessionState`)
A janela é definida por `startMin = InpSessStartHour * 60 + InpSessStartMin` e `endMin = InpSessEndHour * 60 + InpSessEndMin`, suportando três cenários:
1. **Dia inteiro (`startMin == endMin`):** sempre `SESS_LIVE` (`ATIVA`). A âncora (`curAnchor`) é `today0` se `mNow >= startMin`, senão `today0 - 86400`.
2. **Janela *overnight* (`startMin > endMin`, ex.: 20:00 às 07:00):**
   - `mNow >= startMin` $\rightarrow$ `SESS_LIVE` (`ATIVA`), âncora `today0`.
   - `mNow < endMin` $\rightarrow$ `SESS_LIVE` (`ATIVA`), âncora `today0 - 86400`.
   - Entre `endMin` e `startMin` $\rightarrow$ `SESS_DONE` (`ENCERR`), âncora da sessão recém-encerrada (`today0 - 86400`).
3. **Janela no mesmo dia (`startMin < endMin`):**
   - `mNow < startMin` $\rightarrow$ `SESS_PRE` (`AGUARD`).
   - `startMin <= mNow < endMin` $\rightarrow$ `SESS_LIVE` (`ATIVA`).
   - `mNow >= endMin` $\rightarrow$ `SESS_DONE` (`ENCERR`).

#### Reconstrução das Janelas Históricas e Atual
- Calcula quantos candles cabem na duração da janela (`expBars = max(1, durMin / tfMin)`) e exige um mínimo de `minBars = max(1, floor(expBars * 0.5))` barras para considerar uma sessão histórica válida.
- Carrega `needBars = (maxw * 1.45 + 14) * barsPerDay` barras de `InpSessTF`.
- Agrupa barras que caem dentro da janela por sua data-âncora (`bAnchor`):
  - Sessões anteriores (`bAnchor < curAnchor`) com `bars >= minBars` e `open > 0` entram no histórico `histPct[]` com amplitude percentual:
    $$\text{Amplitude\%} = \frac{\text{High}_{\text{sessão}} - \text{Low}_{\text{sessão}}}{\text{Open}_{\text{sessão}}} \times 100$$
  - A sessão correspondente a `curAnchor` alimenta o acumulador atual (`cur`), usado para calcular `Andou%` e `Net%`.

### 3.2. Modo Clássico / Barra Inteira (`InpUseSession = false`) — `ComputeBudgetTF`

Analisa barras completas do timeframe `InpBudgetTF` (padrão `PERIOD_D1`):
- A barra corrente (`r[got - 1]`) fornece `Andou%` e `Net%` com base em `open`, `high`, `low` e `close`.
- As barras anteriores (`0` até `got - 2`) formam o histórico `histPct[]` usando **True Range (TR)** percentual em relação ao fechamento anterior (`prevClose`):
  $$\text{TR} = \max(\text{High} - \text{Low},\ |\text{High} - \text{PrevClose}|,\ |\text{Low} - \text{PrevClose}|)$$
  $$\text{histPct}[k] = \frac{\text{TR}}{\text{PrevClose}} \times 100$$
- Se `InpSkipSundayD1 = true` e `InpBudgetTF == PERIOD_D1`, candles com `day_of_week == 0` (domingo) são ignorados antes de entrar no cálculo.

---

## 4. Estatística do Orçamento (`ComputeBudgetFromHistory`)

A partir do vetor cronológico `hist[]` (onde `hist[n - 1]` é a sessão/barra mais recente), o orçamento `orcPct` é calculado por um de dois métodos (`InpCalcMode`):

1. **`CALC_PERCENTILE` (padrão):**
   - Seleciona as últimas `useN = min(n, max(3, InpSingleWin))` observações e ordena (`ArraySort`).
   - Aplica o percentil `p` (`InpPercentile`, limitado entre `1.0` e `99.0`) com interpolação linear:
     $$\text{rank} = \frac{p}{100} \cdot (\text{useN} - 1)$$
     $$\text{orcPct} = \text{sorted}[\lfloor\text{rank}\rfloor] + (\text{rank} - \lfloor\text{rank}\rfloor) \cdot (\text{sorted}[\lceil\text{rank}\rceil] - \text{sorted}[\lfloor\text{rank}\rfloor])$$

2. **`CALC_MULTI_MEAN`:**
   - Calcula a média aritmética simples para cada janela válida `w` configurada em `InpWindows` (ex.: `"5,10,20,60"`), desde que `n >= w`, e depois faz a **média das médias** das janelas que puderam ser calculadas.
   - Se `InpWindows` estiver vazio, usa `InpSingleWin`.
   - **Fallback:** se o histórico tiver menos barras que todas as janelas configuradas (`winCount == 0`), usa a média simples de todo o histórico disponível.

---

## 5. Métricas Exibidas e Regras de Status

Para cada par, `Build()` exibe uma linha com as colunas abaixo:

| Coluna | Variável | Fórmula / Significado |
| :--- | :--- | :--- |
| **Par** | `sym` | Nome do símbolo no broker. |
| **Orcam%** | `orc` | Orçamento histórico estimado (%). |
| **Andou%** | `andou` | Amplitude realizada na sessão/barra atual: `(high - low) / open * 100`. |
| **Saldo%** | `saldo` | Orçamento restante: `max(0.0, orc - andou)`. |
| **Net%** | `net` | Deslocamento líquido direcional: `(close - open) / open * 100` (com sinal `+/-`). |
| **Pips** | `pips` | `Saldo%` convertido em pips no preço atual: `(saldo / 100 * price) / pip`, onde `pip = point * 10` para ativos de 3 ou 5 dígitos (`GetPipSize`). |
| **SL(p)** | `sl_pips` | Stop Loss sugerido em pips via ATR rolante (`ComputeRollingAtrSL`), independente da sessão: `(ATR_Wilder(InpSlTF, InpSlPeriod) * InpSlMult) / pip`. |
| **Status** | `status` | Classificação baseada no estado da sessão e em `uso = (andou / orc) * 100`. |

### Cores e Status das Linhas

| Condição | Status | Cor de Fundo (RGB) |
| :--- | :--- | :--- |
| Falha ao obter dados (`!ok`) | `s/dados` | Cinza escuro `(40, 40, 40)` |
| `state == SESS_PRE` | `AGUARD` | Azul escuro `(35, 55, 80)` |
| `uso >= InpDangerPct` (padrão `95%`) | `ESGOT` | Vermelho escuro `(95, 0, 0)` |
| `uso >= InpWarnPct` (padrão `70%`) | `APERTA` | Âmbar escuro `(100, 75, 0)` |
| Caso contrário (`uso < InpWarnPct`) | `OK` | Verde escuro `(0, 75, 0)` |

---

## 6. Ciclo de Vida e Renderização

- **`OnInit()`:** constrói a lista de símbolos (`BuildSymbols`) e janelas (`BuildWindows`), registra um log inicial com os pares e parâmetros de fuso/sessão, inicia o timer (`EventSetTimer(InpRefreshSec > 0 ? InpRefreshSec : 5)`) e executa `Build()`.
- **`OnTimer()`:** chama `Build()` periodicamente a cada `InpRefreshSec` segundos.
- **`OnCalculate()`:** executa `Build()` apenas na primeira chamada (`static bool first = true`) para garantir atualização imediata ao anexar ao gráfico; as atualizações subsequentes ficam a cargo do timer.
- **`OnDeinit()`:** cancela o timer (`EventKillTimer()`), remove todos os objetos com prefixo `"ATB_"` (`ObjectsDeleteAll(0, gPrefix)`) e redesenha o gráfico.
- **Desenho:** utiliza `OBJ_RECTANGLE_LABEL` (`RectLabel`) e `OBJ_LABEL` (`TextLabel`) com fonte monoespaçada `"Consolas"` para alinhar as colunas.

---

## 7. Exportação de Estado JSON (`SE_ExportATR`)

Ao final de cada execução de `Build()`, o indicador lê o cache `gRows[]` (sem recalcular) e grava o arquivo `MQL5/Files/app_state/atr_state.json` de forma atômica via `SE_WriteJson()` (escreve `.tmp` e move com `FileMove(..., FILE_REWRITE)`).

Estrutura do JSON gerado:
- Cabeçalho padrão de [`StateExport.mqh`](../../Include/StateExport.mqh) (`SE_Head()`): `ts` (último tick), `ts_local`, `ts_gmt`, `ts_srv` (`TimeTradeServer()`).
- Metadados: `tf`, `windows` (ex.: `"P75(40)"` ou `"5,10,20,60"`), `warn_pct`, `danger_pct`, `sl_tf`, `sl_period`, `sl_mult`, `session` (`"HH:MM-HH:MM"` ou `""`), `session_state` (`"PRE"`, `"LIVE"`, `"DONE"` ou `""`), `user_utc`, `broker_utc`.
- Array `rows`: objetos contendo `sym`, `ok`, `orc`, `andou`, `saldo`, `net`, `pips`, `sl_pips`, `sl_pct`, `uso` e `status`.

---

## 8. Parâmetros de Entrada (`inputs`)

### Símbolos
| Parâmetro | Padrão | Descrição |
| :--- | :--- | :--- |
| `InpSymbols` | `""` | Lista de pares separados por vírgula. Vazio = auto-descoberta dos 28 pares G8. |
| `InpIncludeChart` | `true` | Inclui o par do gráfico no topo quando `InpSymbols` está preenchido. |

### Janela de Sessão e Fuso
| Parâmetro | Padrão | Descrição |
| :--- | :--- | :--- |
| `InpUseSession` | `true` | `true` = janela horária intradiária; `false` = barra inteira de `InpBudgetTF`. |
| `InpUserUtcOffset` | `-4` | Fuso horário do usuário em horas (ex.: `-4` Cuiabá, `-3` Brasília). |
| `InpBrokerUtcOffset` | `99` | Fuso do servidor MT5 (`99` = automático via `TimeCurrent - TimeGMT`). |
| `InpSessStartHour` / `Min` | `20` / `0` | Horário de início da janela no fuso do usuário. |
| `InpSessEndHour` / `Min` | `7` / `0` | Horário de término da janela no fuso do usuário. |
| `InpSessTF` | `PERIOD_H1` | Timeframe usado para reconstruir as janelas da sessão. |
| `InpSkipSundayD1` | `true` | Ignora candles de domingo no modo clássico com `PERIOD_D1`. |
| `InpBudgetTF` | `PERIOD_D1` | Timeframe usado quando `InpUseSession = false`. |

### Cálculo do Orçamento e Limites
| Parâmetro | Padrão | Descrição |
| :--- | :--- | :--- |
| `InpCalcMode` | `CALC_PERCENTILE` | Método estatístico (`CALC_PERCENTILE` ou `CALC_MULTI_MEAN`). |
| `InpPercentile` | `75.0` | Percentil alvo (limitado entre 1 e 99). |
| `InpSingleWin` | `40` | Quantidade de sessões/barras para `CALC_PERCENTILE` (ou janela única em `CALC_MULTI_MEAN`). |
| `InpWindows` | `"5,10,20,60"` | Janelas separadas por vírgula para `CALC_MULTI_MEAN`. |
| `InpWarnPct` | `70.0` | Percentual de uso para status `APERTA` (amarelo). |
| `InpDangerPct` | `95.0` | Percentual de uso para status `ESGOT` (vermelho). |

### Stop Loss por ATR Rolante (Volatilidade Local)
| Parâmetro | Padrão | Descrição |
| :--- | :--- | :--- |
| `InpSlTF` | `PERIOD_H1` | Timeframe usado para o cálculo do ATR rolante (candles fechados). |
| `InpSlPeriod` | `14` | Período do ATR de Wilder. |
| `InpSlMult` | `1.5` | Multiplicador aplicado ao ATR para sugerir o Stop Loss em pips (`SL(p)`). |

### Layout
| Parâmetro | Padrão | Descrição |
| :--- | :--- | :--- |
| `InpX` / `InpY` | `20` / `28` | Coordenadas iniciais do painel (canto superior esquerdo). |
| `InpTableW` / `InpRowH` | `540` / `18` | Largura da tabela e altura de cada linha em pixels. |
| `InpFontSize` | `9` | Tamanho da fonte (`Consolas`). |
| `InpRefreshSec` | `5` | Intervalo do timer de atualização em segundos. |
| `InpTextColor` / `InpHeaderBg` | `clrWhite` / `clrDimGray` | Cor do texto e cor de fundo do título/cabeçalho. |
