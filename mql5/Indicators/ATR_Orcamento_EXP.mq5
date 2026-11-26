//+------------------------------------------------------------------+
//|                                           ATR_Orcamento_EXP.mq5  |
//|        Orçamento de Movimento (ATR / Janela Intradiária)         |
//|                    Camada 4 da pilha operacional                 |
//|                                                                  |
//|  Painel sobreposto ao gráfico. Para cada par da lista mostra:    |
//|   - Orcam% : Orçamento de movimento (% baseado em Percentil ou   |
//|              Média histórica da janela)                          |
//|   - Andou% : amplitude já realizada na sessão/barra corrente     |
//|   - Saldo% : orçamento - andou (>=0) = quanto ainda sobra        |
//|   - Net%   : deslocamento líquido (direção até agora)            |
//|   - Pips   : Saldo% convertido em pips = TETO REALISTA do alvo    |
//|   - SL(p)  : Stop Loss sugerido via ATR rolante (vol. local)     |
//|   - Status : OK / APERTA / ESGOT / AGUARD                        |
//|                                                                  |
//|  Material de estudo. Não é recomendação de investimento.         |
//+------------------------------------------------------------------+
#property copyright "Material de estudo"
#property version   "2.0"
#property indicator_chart_window
#property indicator_plots 0

#include <StateExport.mqh>

//+------------------------------------------------------------------+
//| Enums                                                            |
//+------------------------------------------------------------------+
enum ENUM_BUDGET_CALC
{
   CALC_PERCENTILE,  // Percentil realista
   CALC_MULTI_MEAN   // Média multi-janelas
};

enum ENUM_SESS_STATE
{
   SESS_PRE,   // Antes da janela
   SESS_LIVE,  // Janela aberta
   SESS_DONE   // Janela encerrada/congelada
};

//==================== INPUTS ====================

//--- Símbolos
input string          InpSymbols         = "";              // Pares (vazio = auto: os 28 das 8 moedas)
input bool            InpIncludeChart    = true;            // Incluir o símbolo do gráfico (só se InpSymbols preenchido)

//--- Janela de Sessão e Fuso
input bool            InpUseSession      = true;            // true = janela horária; false = barra inteira de InpBudgetTF
input int             InpUserUtcOffset   = -4;              // Fuso horário do usuário (ex: -4 = Cuiabá, -3 = Brasília, 0 = UTC)
input int             InpBrokerUtcOffset = 99;              // Fuso do servidor MT5 (99 = auto via TimeCurrent-TimeGMT; ou fixo ex: 2, 3, 0)
input int             InpSessStartHour   = 20;              // Início da janela (hora no fuso do usuário, padrão Tóquio = 20h Cuiabá)
input int             InpSessStartMin    = 0;               // Início da janela (minuto)
input int             InpSessEndHour     = 7;               // Fim da janela (hora no fuso do usuário, padrão = 07h Cuiabá)
input int             InpSessEndMin      = 0;               // Fim da janela (minuto)
input ENUM_TIMEFRAMES InpSessTF          = PERIOD_H1;       // Granularidade da sessão (H1 p/ hora cheia; M15/M30 p/ minutos quebrados)
input bool            InpSkipSundayD1    = true;            // No modo TF=D1 clássico, ignora candles de domingo
input ENUM_TIMEFRAMES InpBudgetTF        = PERIOD_D1;       // TF usado apenas quando InpUseSession = false

//--- Cálculo do Orçamento
input ENUM_BUDGET_CALC InpCalcMode       = CALC_PERCENTILE; // Método (Percentil ou Média multi-janelas)
input double          InpPercentile      = 75.0;            // Percentil alvo (ex: 75 ou 80 = teto realista)
input int             InpSingleWin       = 40;              // Quantidade de sessões/barras p/ Percentil (ou janela única na Média)
input string          InpWindows         = "5,10,20,60";    // Janelas p/ CALC_MULTI_MEAN (em sessões/barras)

//--- Limites de Uso (Andou / Orcam)
input double          InpWarnPct         = 70.0;            // Amarelo (APERTA) a partir deste % consumido
input double          InpDangerPct       = 95.0;            // Vermelho (ESGOT) a partir deste % consumido

//--- Stop Loss por ATR Rolante (Volatilidade Local)
input ENUM_TIMEFRAMES InpSlTF            = PERIOD_H1;       // Timeframe do ATR rolante para Stop Loss
input int             InpSlPeriod        = 14;              // Período do ATR rolante (candles)
input double          InpSlMult          = 1.5;             // Multiplicador do ATR para o Stop Loss (ex: 1.5x)

//--- Layout
input int             InpX               = 20;              // Posição X (pixels)
input int             InpY               = 28;              // Posição Y (pixels)
input int             InpTableW          = 540;             // Largura da tabela (pixels)
input int             InpRowH            = 18;              // Altura da linha (pixels)
input int             InpFontSize        = 9;               // Tamanho da fonte
input int             InpRefreshSec      = 5;               // Atualiza a cada X segundos
input color           InpTextColor       = clrWhite;        // Cor do texto
input color           InpHeaderBg        = clrDimGray;      // Cor de fundo do cabeçalho

//==================== STRUCTS E INTERNOS ====================
struct RowCache
{
   string          sym;
   bool            ok;
   double          orc;
   double          andou;
   double          saldo;
   double          net;
   double          pips;
   double          sl_pips;
   double          sl_pct;
   double          uso;
   string          status;
   ENUM_SESS_STATE state;
};

struct SessionAcc
{
   datetime anchor;
   int      bars;
   double   open;
   double   high;
   double   low;
   double   close;
};

string   gPrefix = "ATB_";
string   gSyms[];
int      gWins[];
RowCache gRows[];

//+------------------------------------------------------------------+
//| Utilidades                                                       |
//+------------------------------------------------------------------+
string TFToStr(ENUM_TIMEFRAMES tf)
{
   string s = EnumToString(tf);
   StringReplace(s, "PERIOD_", "");
   return s;
}

// quebra "a,b,c" em vetor de strings limpas
int SplitCsv(string s, string &out[])
{
   ArrayResize(out, 0);
   StringTrimLeft(s); StringTrimRight(s);
   if(StringLen(s) == 0) return 0;
   string parts[];
   int n = StringSplit(s, ',', parts);
   for(int i = 0; i < n; i++)
   {
      string t = parts[i];
      StringTrimLeft(t); StringTrimRight(t);
      if(StringLen(t) > 0)
      {
         int k = ArraySize(out);
         ArrayResize(out, k + 1);
         out[k] = t;
      }
   }
   return ArraySize(out);
}

// Auto-descoberta dos 28 pares entre as 8 moedas: robusto a sufixo do broker
// (o teste é por CURRENCY_BASE/PROFIT + nome, ver IsG8Pair).
string CCY8_ATR[8] = {"USD","EUR","GBP","JPY","CHF","CAD","AUD","NZD"};

// só as letras do símbolo, em maiúsculas: "eurusd.pro" -> "EURUSDPRO"
string SymAlpha(const string sym)
{
   string out = "";
   int n = StringLen(sym);
   for(int i = 0; i < n; i++)
   {
      ushort ch = StringGetCharacter(sym, i);
      if((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z'))
         out += StringSubstr(sym, i, 1);
   }
   StringToUpper(out);
   return out;
}

// O símbolo é par entre duas das 8 moedas?
bool IsG8Pair(const string sym)
{
   string b = SymbolInfoString(sym, SYMBOL_CURRENCY_BASE);
   string q = SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT);
   if(b == q) return false;
   bool okB = false, okQ = false;
   for(int c = 0; c < 8; c++)
   {
      if(CCY8_ATR[c] == b) okB = true;
      if(CCY8_ATR[c] == q) okQ = true;
   }
   if(!okB || !okQ) return false;

   string nm = SymAlpha(sym);
   if(StringFind(nm, b) < 0 || StringFind(nm, q) < 0)
   {
      Print("ATR_Orcamento: ", sym, " ignorado — o broker declara ", b, "/", q,
            ", mas o nome não bate (CFD com moeda de margem?).");
      return false;
   }
   return true;
}

void BuildAll28()
{
   ArrayResize(gSyms, 0);
   bool seen[64]; for(int i = 0; i < 64; i++) seen[i] = false;
   int total = SymbolsTotal(false);
   for(int s = 0; s < total; s++)
   {
      string sym = SymbolName(s, false);
      if(!IsG8Pair(sym)) continue;   // mesma regra do caminho manual
      string b = SymbolInfoString(sym, SYMBOL_CURRENCY_BASE);
      string q = SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT);
      int bi = -1, qi = -1;
      for(int c = 0; c < 8; c++) { if(CCY8_ATR[c] == b) bi = c; if(CCY8_ATR[c] == q) qi = c; }
      int key = (bi < qi) ? bi*8 + qi : qi*8 + bi;
      if(seen[key]) continue;
      if(!SymbolSelect(sym, true)) continue;
      seen[key] = true;
      int n = ArraySize(gSyms); ArrayResize(gSyms, n + 1); gSyms[n] = sym;
   }
}

void BuildSymbols()
{
   string trimmed = InpSymbols;
   StringTrimLeft(trimmed); StringTrimRight(trimmed);
   if(StringLen(trimmed) == 0)   // padrão: os 28 pares automaticamente
   {
      BuildAll28();
      Print("ATR_Orcamento: ", ArraySize(gSyms), " pares auto-detectados (28 esperado).");
      return;
   }
   string wanted[];
   SplitCsv(InpSymbols, wanted);
   if(InpIncludeChart && IsG8Pair(_Symbol))   // gráfico de BTC/ouro não entra
   {
      string cs = _Symbol;
      bool found = false;
      for(int i = 0; i < ArraySize(wanted); i++)
         if(wanted[i] == cs) { found = true; break; }
      if(!found)
      {
         int n = ArraySize(wanted);
         ArrayResize(wanted, n + 1);
         for(int i = n; i > 0; i--) wanted[i] = wanted[i - 1];
         wanted[0] = cs;   // o par do gráfico vai pro topo
      }
   }

   ArrayResize(gSyms, 0);
   for(int i = 0; i < ArraySize(wanted); i++)
   {
      if(!IsG8Pair(wanted[i]))
      {
         Print("ATR_Orcamento: ", wanted[i], " ignorado (não é par das 8 moedas ou não existe no broker).");
         continue;
      }
      if(!SymbolSelect(wanted[i], true)) continue;   // garante que o broker carregue o símbolo
      int n = ArraySize(gSyms); ArrayResize(gSyms, n + 1); gSyms[n] = wanted[i];
   }
   if(ArraySize(gSyms) == 0)   // lista manual inteira caiu fora: volta pro auto
   {
      Print("ATR_Orcamento: lista manual sem par válido — usando auto-detecção.");
      BuildAll28();
   }
}

void BuildWindows()
{
   ArrayResize(gWins, 0);
   string parts[];
   string s = InpWindows;
   StringTrimLeft(s); StringTrimRight(s);
   if(StringLen(s) == 0) return;
   int n = StringSplit(s, ',', parts);
   for(int i = 0; i < n; i++)
   {
      string t = parts[i];
      StringTrimLeft(t); StringTrimRight(t);
      int v = (int)StringToInteger(t);
      if(v > 0)
      {
         int k = ArraySize(gWins);
         ArrayResize(gWins, k + 1);
         gWins[k] = v;
      }
   }
}

//+------------------------------------------------------------------+
//| Fuso Horário e Pip Size                                          |
//+------------------------------------------------------------------+
int ResolveBrokerUtcOffset()
{
   static int lastValidOffset = 2;
   if(InpBrokerUtcOffset != 99)
   {
      return (int)MathMax(-12, MathMin(14, InpBrokerUtcOffset));
   }
   long diffSec = (long)TimeCurrent() - (long)TimeGMT();
   if(MathAbs((double)diffSec) <= 14.0 * 3600.0)
   {
      lastValidOffset = (int)MathRound((double)diffSec / 3600.0);
   }
   return lastValidOffset;
}

datetime ToUserTime(datetime srvTime, int brokerUtc)
{
   return (datetime)((long)srvTime + (long)(InpUserUtcOffset - brokerUtc) * 3600L);
}

double GetPipSize(const string sym)
{
   double point  = SymbolInfoDouble(sym, SYMBOL_POINT);
   int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double pip    = point;
   if(digits == 3 || digits == 5) pip = point * 10.0;
   if(pip <= 0.0) pip = (point > 0.0) ? point : 0.0001;
   return pip;
}

int GetMaxWindow()
{
   if(InpCalcMode == CALC_PERCENTILE)
      return MathMax(3, InpSingleWin);
   int maxw = (ArraySize(gWins) == 0) ? InpSingleWin : 0;
   for(int i = 0; i < ArraySize(gWins); i++)
   {
      if(gWins[i] > maxw) maxw = gWins[i];
   }
   return MathMax(3, maxw);
}

string MethodToStr()
{
   if(InpCalcMode == CALC_PERCENTILE)
      return StringFormat("P%d(%d)", (int)MathRound(InpPercentile), InpSingleWin);
   else
      return StringFormat("Média(%s)", (ArraySize(gWins) > 0 ? InpWindows : IntegerToString(InpSingleWin)));
}

//+------------------------------------------------------------------+
//| Estado da Sessão e Âncora Atual                                  |
//+------------------------------------------------------------------+
ENUM_SESS_STATE GetSessionState(int brokerUtc, datetime &outCurAnchor)
{
   datetime userNow = ToUserTime(TimeCurrent(), brokerUtc);
   MqlDateTime dtNow;
   TimeToStruct(userNow, dtNow);
   int mNow = dtNow.hour * 60 + dtNow.min;
   datetime today0 = userNow - (datetime)(dtNow.hour * 3600 + dtNow.min * 60 + dtNow.sec);

   int startMin = InpSessStartHour * 60 + InpSessStartMin;
   int endMin   = InpSessEndHour   * 60 + InpSessEndMin;
   bool fullDay   = (startMin == endMin);
   bool overnight = (startMin > endMin);

   ENUM_SESS_STATE sessState = SESS_LIVE;
   datetime curAnchor = today0;

   if(fullDay)
   {
      curAnchor = (mNow >= startMin) ? today0 : (datetime)(today0 - 86400);
      sessState = SESS_LIVE;
   }
   else if(overnight)
   {
      if(mNow >= startMin)
      {
         curAnchor = today0;
         sessState = SESS_LIVE;
      }
      else if(mNow < endMin)
      {
         curAnchor = (datetime)(today0 - 86400);
         sessState = SESS_LIVE;
      }
      else
      {
         curAnchor = (datetime)(today0 - 86400);
         sessState = SESS_DONE;
      }
   }
   else // janela no mesmo dia
   {
      curAnchor = today0;
      if(mNow < startMin)       sessState = SESS_PRE;
      else if(mNow < endMin)    sessState = SESS_LIVE;
      else                      sessState = SESS_DONE;
   }

   outCurAnchor = curAnchor;
   return sessState;
}

//+------------------------------------------------------------------+
//| Estatística: Percentil ou Média Multi-Janelas                    |
//| hist[] em ordem cronológica (hist[n-1] = mais recente)           |
//+------------------------------------------------------------------+
bool ComputeBudgetFromHistory(const double &hist[], double &orcPct)
{
   int n = ArraySize(hist);
   if(n <= 0) return false;

   if(InpCalcMode == CALC_PERCENTILE)
   {
      int targetWin = MathMax(3, InpSingleWin);
      int useN = MathMin(n, targetWin);
      if(useN < 1) return false;

      double sorted[];
      ArrayResize(sorted, useN);
      for(int i = 0; i < useN; i++)
         sorted[i] = hist[n - useN + i];

      ArraySort(sorted);

      double p = MathMax(1.0, MathMin(99.0, InpPercentile));
      double rank = (p / 100.0) * (double)(useN - 1);
      int idxLower = (int)MathFloor(rank);
      int idxUpper = (int)MathCeil(rank);
      double fraction = rank - (double)idxLower;

      if(idxLower == idxUpper || idxUpper >= useN)
         orcPct = sorted[idxLower];
      else
         orcPct = sorted[idxLower] + fraction * (sorted[idxUpper] - sorted[idxLower]);
   }
   else // CALC_MULTI_MEAN
   {
      int nw = ArraySize(gWins);
      double sumMeans = 0.0;
      int winCount = 0;

      if(nw > 0)
      {
         for(int k = 0; k < nw; k++)
         {
            int w = gWins[k];
            if(w <= 0 || n < w) continue;
            double s = 0.0;
            for(int j = n - w; j < n; j++) s += hist[j];
            sumMeans += (s / (double)w);
            winCount++;
         }
      }
      else
      {
         int w = MathMax(1, InpSingleWin);
         if(n >= w)
         {
            double s = 0.0;
            for(int j = n - w; j < n; j++) s += hist[j];
            sumMeans = (s / (double)w);
            winCount = 1;
         }
      }

      if(winCount > 0)
      {
         orcPct = sumMeans / (double)winCount;
      }
      else
      {
         // Fallback: média de todo o histórico disponível
         double s = 0.0;
         for(int j = 0; j < n; j++) s += hist[j];
         orcPct = s / (double)n;
      }
   }

   return (orcPct > 0.0);
}

//+------------------------------------------------------------------+
//| Modo Sessão Horária: Reconstrução das Janelas Intradiárias       |
//+------------------------------------------------------------------+
bool ComputeBudgetSession(const string sym, double &orcPct, double &andouPct,
                          double &saldoPct, double &saldoPips, double &usoPct, double &netPct,
                          ENUM_SESS_STATE &sessState)
{
   int brokerUtc = ResolveBrokerUtcOffset();
   datetime curAnchor = 0;
   sessState = GetSessionState(brokerUtc, curAnchor);

   int startMin = InpSessStartHour * 60 + InpSessStartMin;
   int endMin   = InpSessEndHour   * 60 + InpSessEndMin;
   bool fullDay   = (startMin == endMin);
   bool overnight = (startMin > endMin);

   int durMin = 0;
   if(fullDay) durMin = 1440;
   else if(overnight) durMin = (1440 - startMin) + endMin;
   else durMin = endMin - startMin;

   int tfMin = PeriodSeconds(InpSessTF) / 60;
   if(tfMin <= 0) tfMin = 60;
   int expBars = MathMax(1, durMin / tfMin);
   int minBars = MathMax(1, (int)MathFloor((double)expBars * 0.5));

   int maxw = GetMaxWindow();
   int barsPerDay = MathMax(1, 1440 / tfMin);
   int needBars = (int)((maxw * 1.45 + 14.0) * (double)barsPerDay);
   if(needBars < 100) needBars = 100;

   MqlRates r[];
   ArraySetAsSeries(r, false);
   int got = CopyRates(sym, InpSessTF, 0, needBars, r);
   if(got < minBars) return false;

   SessionAcc act;
   act.anchor = 0;
   act.bars   = 0;
   act.open   = 0.0;
   act.high   = 0.0;
   act.low    = 0.0;
   act.close  = 0.0;

   SessionAcc cur;
   cur.anchor = curAnchor;
   cur.bars   = 0;
   cur.open   = 0.0;
   cur.high   = 0.0;
   cur.low    = 0.0;
   cur.close  = 0.0;

   double histPct[];
   ArrayResize(histPct, 0);

   for(int i = 0; i < got; i++)
   {
      datetime uTime = ToUserTime(r[i].time, brokerUtc);
      MqlDateTime bdt;
      TimeToStruct(uTime, bdt);
      int bMin = bdt.hour * 60 + bdt.min;
      datetime bDay0 = uTime - (datetime)(bdt.hour * 3600 + bdt.min * 60 + bdt.sec);

      bool inWindow = false;
      datetime bAnchor = 0;

      if(fullDay)
      {
         inWindow = true;
         bAnchor = (bMin >= startMin) ? bDay0 : (datetime)(bDay0 - 86400);
      }
      else if(overnight)
      {
         if(bMin >= startMin)
         {
            inWindow = true;
            bAnchor = bDay0;
         }
         else if(bMin < endMin)
         {
            inWindow = true;
            bAnchor = (datetime)(bDay0 - 86400);
         }
      }
      else
      {
         if(bMin >= startMin && bMin < endMin)
         {
            inWindow = true;
            bAnchor = bDay0;
         }
      }

      if(!inWindow) continue;

      if(bAnchor > curAnchor) continue;

      if(bAnchor == curAnchor)
      {
         if(act.bars > 0)
         {
            if(act.bars >= minBars && act.open > 0.0)
            {
               int sz = ArraySize(histPct);
               ArrayResize(histPct, sz + 1);
               histPct[sz] = (act.high - act.low) / act.open * 100.0;
            }
            act.bars = 0;
         }

         if(cur.bars == 0)
         {
            cur.open  = r[i].open;
            cur.high  = r[i].high;
            cur.low   = r[i].low;
            cur.close = r[i].close;
            cur.bars  = 1;
         }
         else
         {
            cur.high  = MathMax(cur.high, r[i].high);
            cur.low   = MathMin(cur.low, r[i].low);
            cur.close = r[i].close;
            cur.bars++;
         }
         continue;
      }

      // bAnchor < curAnchor: histórico
      if(act.bars > 0 && bAnchor != act.anchor)
      {
         if(act.bars >= minBars && act.open > 0.0)
         {
            int sz = ArraySize(histPct);
            ArrayResize(histPct, sz + 1);
            histPct[sz] = (act.high - act.low) / act.open * 100.0;
         }
         act.bars = 0;
      }

      if(act.bars == 0)
      {
         act.anchor = bAnchor;
         act.open   = r[i].open;
         act.high   = r[i].high;
         act.low    = r[i].low;
         act.close  = r[i].close;
         act.bars   = 1;
      }
      else
      {
         act.high  = MathMax(act.high, r[i].high);
         act.low   = MathMin(act.low, r[i].low);
         act.close = r[i].close;
         act.bars++;
      }
   }

   if(act.bars >= minBars && act.open > 0.0)
   {
      int sz = ArraySize(histPct);
      ArrayResize(histPct, sz + 1);
      histPct[sz] = (act.high - act.low) / act.open * 100.0;
      act.bars = 0;
   }

   if(!ComputeBudgetFromHistory(histPct, orcPct)) return false;
   if(orcPct <= 0.0) return false;

   if(cur.bars > 0 && cur.open > 0.0)
   {
      andouPct = (cur.high - cur.low) / cur.open * 100.0;
      netPct   = (cur.close - cur.open) / cur.open * 100.0;
   }
   else
   {
      andouPct = 0.0;
      netPct   = 0.0;
   }

   saldoPct  = MathMax(0.0, orcPct - andouPct);
   usoPct    = (orcPct > 0.0) ? (andouPct / orcPct * 100.0) : 0.0;

   double price = (cur.bars > 0 && cur.close > 0.0) ? cur.close : r[got - 1].close;
   if(price <= 0.0) price = SymbolInfoDouble(sym, SYMBOL_BID);
   if(price <= 0.0) return false;

   double pip = GetPipSize(sym);
   saldoPips = (saldoPct / 100.0 * price) / pip;
   return true;
}

//+------------------------------------------------------------------+
//| Modo Clássico (Barra inteira InpBudgetTF)                        |
//+------------------------------------------------------------------+
bool ComputeBudgetTF(const string sym, double &orcPct, double &andouPct,
                     double &saldoPct, double &saldoPips, double &usoPct, double &netPct)
{
   int maxw = GetMaxWindow();
   int needBars = (int)((double)maxw * 1.5) + 30;
   if(needBars < 50) needBars = 50;

   MqlRates r[];
   ArraySetAsSeries(r, false);
   int got = CopyRates(sym, InpBudgetTF, 0, needBars, r);
   if(got < 3) return false;

   double curOpen = r[got - 1].open;
   double curHigh = r[got - 1].high;
   double curLow  = r[got - 1].low;
   double price   = r[got - 1].close;
   if(curOpen <= 0.0 || price <= 0.0) return false;

   andouPct = (curHigh - curLow) / curOpen * 100.0;
   netPct   = (price - curOpen) / curOpen * 100.0;

   double histPct[];
   ArrayResize(histPct, 0);
   double prevClose = -1.0;

   for(int i = 0; i <= got - 2; i++)
   {
      if(InpSkipSundayD1 && InpBudgetTF == PERIOD_D1)
      {
         MqlDateTime dt;
         TimeToStruct(r[i].time, dt);
         if(dt.day_of_week == 0)
            continue; // pula candle de domingo
      }

      if(prevClose > 0.0)
      {
         double hl = r[i].high - r[i].low;
         double hc = MathAbs(r[i].high - prevClose);
         double lc = MathAbs(r[i].low  - prevClose);
         double tr = MathMax(hl, MathMax(hc, lc));

         int sz = ArraySize(histPct);
         ArrayResize(histPct, sz + 1);
         histPct[sz] = tr / prevClose * 100.0;
      }
      prevClose = r[i].close;
   }

   if(!ComputeBudgetFromHistory(histPct, orcPct)) return false;
   if(orcPct <= 0.0) return false;

   saldoPct  = MathMax(0.0, orcPct - andouPct);
   usoPct    = (orcPct > 0.0) ? (andouPct / orcPct * 100.0) : 0.0;
   double pip = GetPipSize(sym);
   saldoPips = (saldoPct / 100.0 * price) / pip;
   return true;
}

//+------------------------------------------------------------------+
//| Despachante do Orçamento                                         |
//+------------------------------------------------------------------+
bool ComputeBudget(const string sym, double &orcPct, double &andouPct,
                   double &saldoPct, double &saldoPips, double &usoPct, double &netPct,
                   ENUM_SESS_STATE &sessState)
{
   if(InpUseSession)
      return ComputeBudgetSession(sym, orcPct, andouPct, saldoPct, saldoPips, usoPct, netPct, sessState);
   else
   {
      sessState = SESS_LIVE;
      return ComputeBudgetTF(sym, orcPct, andouPct, saldoPct, saldoPips, usoPct, netPct);
   }
}

//+------------------------------------------------------------------+
//| Stop Loss por ATR Rolante (Volatilidade Local, sem trava)        |
//+------------------------------------------------------------------+
bool ComputeRollingAtrSL(const string sym, double &slPips, double &slPct)
{
   slPips = 0.0;
   slPct  = 0.0;

   int period = MathMax(2, InpSlPeriod);
   double mult = (InpSlMult > 0.0) ? InpSlMult : 1.0;
   int needBars = period * 3 + 10;

   MqlRates r[];
   ArraySetAsSeries(r, false);
   int got = CopyRates(sym, InpSlTF, 0, needBars, r);
   // usa apenas candles fechados (0 .. got-2) para o SL não oscilar no tick inicial
   if(got < 3) return false;

   int closedEnd = got - 2;
   int trCount = closedEnd; // índices 1 .. closedEnd
   if(trCount < 1) return false;

   double tr[];
   ArrayResize(tr, trCount);
   for(int i = 1; i <= closedEnd; i++)
   {
      double prevC = r[i - 1].close;
      double hl    = r[i].high - r[i].low;
      double hc    = MathAbs(r[i].high - prevC);
      double lc    = MathAbs(r[i].low  - prevC);
      tr[i - 1]    = MathMax(hl, MathMax(hc, lc));
   }

   double atr = 0.0;
   if(trCount >= period)
   {
      double sum = 0.0;
      for(int i = 0; i < period; i++) sum += tr[i];
      atr = sum / (double)period;

      // Suavização de Wilder nos candles subsequentes
      for(int i = period; i < trCount; i++)
         atr = (atr * (double)(period - 1) + tr[i]) / (double)period;
   }
   else
   {
      double sum = 0.0;
      for(int i = 0; i < trCount; i++) sum += tr[i];
      atr = sum / (double)trCount;
   }

   if(atr <= 0.0) return false;

   double price = r[got - 1].close;
   if(price <= 0.0) price = SymbolInfoDouble(sym, SYMBOL_BID);
   if(price <= 0.0) return false;

   double pip = GetPipSize(sym);
   double slPrice = atr * mult;
   slPips = slPrice / pip;
   slPct  = slPrice / price * 100.0;
   return true;
}

//+------------------------------------------------------------------+
//| Desenho                                                          |
//+------------------------------------------------------------------+
void RectLabel(string name, int x, int y, int w, int h, color bg)
{
   string nm = gPrefix + name;
   if(ObjectFind(0, nm) < 0) ObjectCreate(0, nm, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, nm, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nm, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, nm, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, nm, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, nm, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, nm, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, nm, OBJPROP_COLOR, clrBlack);
   ObjectSetInteger(0, nm, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, nm, OBJPROP_BACK, false);
   ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
}

void TextLabel(string name, int x, int y, string txt, color col)
{
   string nm = gPrefix + name;
   if(ObjectFind(0, nm) < 0) ObjectCreate(0, nm, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, nm, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nm, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, nm, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetString (0, nm, OBJPROP_TEXT, txt);
   ObjectSetString (0, nm, OBJPROP_FONT, "Consolas");   // monoespaçada p/ alinhar colunas
   ObjectSetInteger(0, nm, OBJPROP_FONTSIZE, InpFontSize);
   ObjectSetInteger(0, nm, OBJPROP_COLOR, col);
   ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
}

//+------------------------------------------------------------------+
//| Atualização do Painel                                            |
//+------------------------------------------------------------------+
void Build()
{
   ObjectsDeleteAll(0, gPrefix);

   int x = InpX, y = InpY, w = InpTableW, h = InpRowH;

   // título
   string titleStr = "";
   if(InpUseSession)
   {
      int brokerUtc = ResolveBrokerUtcOffset();
      datetime curAnchor = 0;
      ENUM_SESS_STATE st = GetSessionState(brokerUtc, curAnchor);
      string stStr = "ATIVA";
      if(st == SESS_PRE)       stStr = "AGUARD";
      else if(st == SESS_DONE) stStr = "ENCERR";

      titleStr = StringFormat("ORCAM %02d:%02d-%02d:%02d UTC%+d (%s) [%s] | %s",
                              InpSessStartHour, InpSessStartMin,
                              InpSessEndHour, InpSessEndMin,
                              InpUserUtcOffset,
                              TFToStr(InpSessTF),
                              stStr,
                              MethodToStr());
   }
   else
   {
      titleStr = StringFormat("ORCAMENTO ATR | TF=%s | %s",
                              TFToStr(InpBudgetTF),
                              MethodToStr());
   }

   RectLabel("title_bg", x, y, w, h, InpHeaderBg);
   TextLabel("title", x + 4, y + 2, titleStr, InpTextColor);
   y += h;

   // cabeçalho
   RectLabel("hdr_bg", x, y, w, h, InpHeaderBg);
   TextLabel("hdr", x + 4, y + 2,
             StringFormat("%-8s %7s %7s %7s %6s %7s %6s  %-6s",
                          "Par", "Orcam%", "Andou%", "Saldo%", "Net%", "Pips", "SL(p)", "Status"),
             InpTextColor);
   y += h;

   int nSyms = ArraySize(gSyms);
   ArrayResize(gRows, nSyms);

   for(int i = 0; i < nSyms; i++)
   {
      string sym = gSyms[i];
      gRows[i].sym = sym;

      double orc = 0.0, andou = 0.0, saldo = 0.0, pips = 0.0, uso = 0.0, net = 0.0;
      double slPips = 0.0, slPct = 0.0;
      ENUM_SESS_STATE state = SESS_LIVE;
      bool ok = ComputeBudget(sym, orc, andou, saldo, pips, uso, net, state);
      bool slOk = ComputeRollingAtrSL(sym, slPips, slPct);

      gRows[i].ok      = ok;
      gRows[i].orc     = orc;
      gRows[i].andou   = andou;
      gRows[i].saldo   = saldo;
      gRows[i].pips    = pips;
      gRows[i].sl_pips = slOk ? slPips : 0.0;
      gRows[i].sl_pct  = slOk ? slPct  : 0.0;
      gRows[i].uso     = uso;
      gRows[i].net     = net;
      gRows[i].state   = state;

      if(!ok)
      {
         gRows[i].status = "s/dados";
         RectLabel("row" + IntegerToString(i), x, y, w, h, (color)C'40,40,40');
         TextLabel("txt" + IntegerToString(i), x + 4, y + 2,
                   StringFormat("%-8s %7s %7s %7s %6s %7s %6s  %-6s",
                                sym, "-", "-", "-", "-", "-",
                                slOk ? StringFormat("%.0f", slPips) : "-", "s/dados"),
                   InpTextColor);
         y += h;
         continue;
      }

      color  bg;
      string status;
      if(state == SESS_PRE)
      {
         bg = (color)C'35,55,80';
         status = "AGUARD";
      }
      else if(uso >= InpDangerPct)
      {
         bg = (color)C'95,0,0';
         status = "ESGOT";
      }
      else if(uso >= InpWarnPct)
      {
         bg = (color)C'100,75,0';
         status = "APERTA";
      }
      else
      {
         bg = (color)C'0,75,0';
         status = "OK";
      }

      gRows[i].status = status;

      RectLabel("row" + IntegerToString(i), x, y, w, h, bg);
      TextLabel("txt" + IntegerToString(i), x + 4, y + 2,
                StringFormat("%-8s %7.2f %7.2f %7.2f %+6.2f %7.0f %6s  %-6s",
                             sym, orc, andou, saldo, net, pips,
                             slOk ? StringFormat("%.0f", slPips) : "-", status),
                InpTextColor);
      y += h;
   }

   ChartRedraw(0);
   SE_ExportATR();
}

//+------------------------------------------------------------------+
//| Export: exporta o estado do painel p/ Files/app_state/atr_state.json
//| Lê diretamente do cache gRows[] sem recalcular.                  |
//+------------------------------------------------------------------+
void SE_ExportATR()
{
   int nRows = ArraySize(gRows);
   string rows = "";
   for(int i = 0; i < nRows; i++)
   {
      if(rows != "") rows += ",";
      rows += "{\"sym\":\"" + SE_JsonEsc(gRows[i].sym) + "\"" +
              ",\"ok\":" + (gRows[i].ok ? "true" : "false") +
              ",\"orc\":"   + SE_Num(gRows[i].ok ? gRows[i].orc   : 0.0, 3) +
              ",\"andou\":" + SE_Num(gRows[i].ok ? gRows[i].andou : 0.0, 3) +
              ",\"saldo\":" + SE_Num(gRows[i].ok ? gRows[i].saldo : 0.0, 3) +
              ",\"net\":"   + SE_Num(gRows[i].ok ? gRows[i].net   : 0.0, 3) +
              ",\"pips\":"  + SE_Num(gRows[i].ok ? gRows[i].pips  : 0.0, 0) +
              ",\"sl_pips\":" + SE_Num(gRows[i].sl_pips, 1) +
              ",\"sl_pct\":"  + SE_Num(gRows[i].sl_pct,  3) +
              ",\"uso\":"   + SE_Num(gRows[i].ok ? gRows[i].uso   : 0.0, 1) +
              ",\"status\":\"" + gRows[i].status + "\"}";
   }

   int brokerUtc = ResolveBrokerUtcOffset();
   string sessStr = "";
   string sessStateJson = "";
   if(InpUseSession)
   {
      sessStr = StringFormat("%02d:%02d-%02d:%02d",
                             InpSessStartHour, InpSessStartMin,
                             InpSessEndHour, InpSessEndMin);
      datetime curAnchor = 0;
      ENUM_SESS_STATE st = GetSessionState(brokerUtc, curAnchor);
      if(st == SESS_PRE)       sessStateJson = "PRE";
      else if(st == SESS_DONE) sessStateJson = "DONE";
      else                     sessStateJson = "LIVE";
   }

   string j = "{" + SE_Head() +
              ",\"tf\":\"" + SE_TfName(InpUseSession ? InpSessTF : InpBudgetTF) + "\"" +
              ",\"windows\":\"" + SE_JsonEsc(InpCalcMode == CALC_PERCENTILE ?
                                             StringFormat("P%d(%d)", (int)MathRound(InpPercentile), InpSingleWin) :
                                             (ArraySize(gWins) > 0 ? InpWindows : IntegerToString(InpSingleWin))) + "\"" +
              ",\"warn_pct\":" + SE_Num(InpWarnPct, 1) +
              ",\"danger_pct\":" + SE_Num(InpDangerPct, 1) +
              ",\"sl_tf\":\"" + SE_TfName(InpSlTF) + "\"" +
              ",\"sl_period\":" + IntegerToString(InpSlPeriod) +
              ",\"sl_mult\":" + SE_Num(InpSlMult, 2) +
              ",\"session\":\"" + SE_JsonEsc(sessStr) + "\"" +
              ",\"session_state\":\"" + sessStateJson + "\"" +
              ",\"user_utc\":" + IntegerToString(InpUserUtcOffset) +
              ",\"broker_utc\":" + IntegerToString(brokerUtc) +
              ",\"rows\":[" + rows + "]}";
   SE_WriteJson("atr_state.json", j);
}

//+------------------------------------------------------------------+
//| Eventos                                                          |
//+------------------------------------------------------------------+
int OnInit()
{
   BuildSymbols();
   BuildWindows();

   string lst = "";
   for(int i = 0; i < ArraySize(gSyms); i++) lst += ((i > 0) ? "," : "") + gSyms[i];

   int brokerUtc = ResolveBrokerUtcOffset();
   string sessInfo = InpUseSession ?
      StringFormat("janela %02d:%02d-%02d:%02d (fuso user UTC%+d, broker UTC%+d, TF=%s)",
                   InpSessStartHour, InpSessStartMin, InpSessEndHour, InpSessEndMin,
                   InpUserUtcOffset, brokerUtc, TFToStr(InpSessTF)) :
      StringFormat("modo barra inteira (TF=%s, fuso user UTC%+d, broker UTC%+d)",
                   TFToStr(InpBudgetTF), InpUserUtcOffset, brokerUtc);

   Print("ATR_Orcamento v2.0 (filtro G8+nome) em ", _Symbol, ": ",
         ArraySize(gSyms), " pares -> ", lst, " | ", sessInfo);

   EventSetTimer(InpRefreshSec > 0 ? InpRefreshSec : 5);
   Build();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   ObjectsDeleteAll(0, gPrefix);
   ChartRedraw(0);
}

void OnTimer()
{
   Build();
}

int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
{
   static bool first = true;
   if(first) { Build(); first = false; }
   return rates_total;
}
//+------------------------------------------------------------------+
