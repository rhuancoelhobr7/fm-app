//+------------------------------------------------------------------+
//|                                               ATR_Orcamento.mq5   |
//|        Orçamento de Movimento (ATR)                              |
//|                    Camada 4 da pilha operacional                  |
//|                                                                   |
//|  Painel sobreposto ao gráfico. Para cada par da lista mostra:     |
//|   - Orcam% : ATR% médio de várias janelas (a "média da            |
//|              volatilidade") = quanto o par costuma andar na semana|
//|   - Andou% : amplitude já realizada na semana corrente            |
//|   - Saldo% : orçamento - andou (>=0) = quanto ainda sobra         |
//|   - Net%   : deslocamento líquido da semana (direção até agora)    |
//|   - Pips   : Saldo% convertido em pips = TETO REALISTA do alvo     |
//|   - Status : OK / APERTA / ESGOT (cor por % do orçamento usado)   |
//|                                                                   |
//|  Material de estudo. Não é recomendação de investimento.          |
//+------------------------------------------------------------------+
#property copyright "Material de estudo"
#property version   "1.2"
#property indicator_chart_window
#property indicator_plots 0

#include <StateExport.mqh>

//==================== INPUTS ====================

//--- Símbolos e timeframe do orçamento
input string          InpSymbols      = "";            // Pares (vazio = auto: os 28 das 8 moedas)
input bool            InpIncludeChart = true;          // Incluir o símbolo do gráfico (só se InpSymbols preenchido)
input ENUM_TIMEFRAMES InpBudgetTF     = PERIOD_D1;     // TF do orçamento (D1=dia, W1=semana, etc.)

//--- Janelas da "média da volatilidade" (em barras do InpBudgetTF)
input string InpWindows   = "4,12,26,52,104,156";      // Janelas p/ média do ATR (vazio = usa InpSingleWin)
input int    InpSingleWin = 14;                        // Janela única (usada só se InpWindows vazio)

//--- Limites de uso do orçamento (% consumido = Andou/Orcam)
input double InpWarnPct   = 50.0;                      // Amarelo (APERTA) a partir deste % consumido
input double InpDangerPct = 80.0;                      // Vermelho (ESGOT) a partir deste % consumido

//--- Layout
input int   InpX          = 20;                        // Posição X (pixels)
input int   InpY          = 28;                        // Posição Y (pixels)
input int   InpTableW     = 480;                       // Largura da tabela (pixels)
input int   InpRowH       = 18;                        // Altura da linha (pixels)
input int   InpFontSize   = 9;                         // Tamanho da fonte
input int   InpRefreshSec = 2;                         // Atualiza a cada X segundos
input color InpTextColor  = clrWhite;                  // Cor do texto
input color InpHeaderBg   = clrDimGray;                // Cor de fundo do cabeçalho

//==================== INTERNOS ====================
string gPrefix = "ATB_";
string gSyms[];
int    gWins[];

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
//
// Duas checagens, porque nenhuma sozinha basta:
//  1. CURRENCY_BASE/PROFIT (não o nome) — aguenta sufixo do broker e derruba
//     BTCUSD (base BTC) e XAUUSD (base XAU). Símbolo inexistente devolve
//     string vazia e cai aqui também.
//  2. o NOME tem que conter as duas moedas declaradas — CFD de cripto/índice
//     costuma vir declarado com a moeda de MARGEM (quase sempre USD) no lugar
//     da base, e aí passa na checagem 1 se fingindo de par G8. Pior: como o
//     BuildAll28 deduplica por par de moedas, esse impostor pode tomar a vaga
//     do par de verdade. O nome é o desempate.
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

   // a lista manual também passa pelo filtro das 8 moedas: o orçamento só faz
   // sentido pra par de cesta, e uma lista velha salva no gráfico (o default
   // antigo era manual) não pode arrastar cripto pro painel nem pro JSON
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
//| Cálculo do orçamento de um símbolo                               |
//|  ATR de cada janela = média SIMPLES do TR sobre semanas          |
//|  COMPLETAS (barras 1..w). A semana corrente (barra 0) entra      |
//|  apenas no "já andou", nunca no ATR — senão a semana parcial      |
//|  diluiria o orçamento.                                            |
//+------------------------------------------------------------------+
bool ComputeBudget(const string sym, double &orcPct, double &andouPct,
                   double &saldoPct, double &saldoPips, double &usoPct, double &netPct)
{
   // maior janela necessária
   int maxw = (ArraySize(gWins) == 0) ? InpSingleWin : 0;
   for(int i = 0; i < ArraySize(gWins); i++)
      if(gWins[i] > maxw) maxw = gWins[i];
   int need = maxw + 2;   // TR da barra i usa o fechamento da barra i+1

   MqlRates r[];
   ArraySetAsSeries(r, true);
   int got = CopyRates(sym, InpBudgetTF, 0, need, r);
   if(got < 3) return false;

   double price = r[0].close;
   if(price <= 0) return false;

   // tamanho do pip
   double point  = SymbolInfoDouble(sym, SYMBOL_POINT);
   int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double pip    = point;
   if(digits == 3 || digits == 5) pip = point * 10.0;
   if(pip <= 0) pip = (point > 0) ? point : 0.0001;

   // "já andou" = amplitude realizada da janela corrente (barra 0)
   double wkOpen = r[0].open, wkHigh = r[0].high, wkLow = r[0].low;
   if(wkOpen <= 0) return false;
   andouPct = (wkHigh - wkLow) / wkOpen * 100.0;
   netPct   = (price - wkOpen) / wkOpen * 100.0;

   // média da volatilidade
   double sumPct = 0; int cnt = 0;
   int nw = ArraySize(gWins);

   if(nw > 0)
   {
      for(int k = 0; k < nw; k++)
      {
         int w = gWins[k];
         if(got < w + 2) continue;       // sem histórico p/ essa janela
         double s = 0;
         for(int i = 1; i <= w; i++)
         {
            double hl = r[i].high - r[i].low;
            double hc = MathAbs(r[i].high - r[i + 1].close);
            double lc = MathAbs(r[i].low  - r[i + 1].close);
            s += MathMax(hl, MathMax(hc, lc));
         }
         sumPct += (s / w) / price * 100.0;
         cnt++;
      }
   }
   else
   {
      int w = InpSingleWin;
      if(got >= w + 2)
      {
         double s = 0;
         for(int i = 1; i <= w; i++)
         {
            double hl = r[i].high - r[i].low;
            double hc = MathAbs(r[i].high - r[i + 1].close);
            double lc = MathAbs(r[i].low  - r[i + 1].close);
            s += MathMax(hl, MathMax(hc, lc));
         }
         sumPct += (s / w) / price * 100.0;
         cnt++;
      }
   }
   if(cnt == 0) return false;

   orcPct    = sumPct / cnt;
   saldoPct  = orcPct - andouPct;
   if(saldoPct < 0) saldoPct = 0;
   usoPct    = (orcPct > 0) ? andouPct / orcPct * 100.0 : 0;
   saldoPips = (saldoPct / 100.0 * price) / pip;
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

void Build()
{
   ObjectsDeleteAll(0, gPrefix);

   int x = InpX, y = InpY, w = InpTableW, h = InpRowH;

   // título
   RectLabel("title_bg", x, y, w, h, InpHeaderBg);
   TextLabel("title", x + 4, y + 2,
             StringFormat("ORCAMENTO ATR  |  TF=%s  |  janelas=%s",
                          TFToStr(InpBudgetTF),
                          (ArraySize(gWins) > 0 ? InpWindows : IntegerToString(InpSingleWin))),
             InpTextColor);
   y += h;

   // cabeçalho
   RectLabel("hdr_bg", x, y, w, h, InpHeaderBg);
   TextLabel("hdr", x + 4, y + 2,
             StringFormat("%-8s %7s %7s %7s %6s %7s  %-6s",
                          "Par", "Orcam%", "Andou%", "Saldo%", "Net%", "Pips", "Status"),
             InpTextColor);
   y += h;

   for(int i = 0; i < ArraySize(gSyms); i++)
   {
      string sym = gSyms[i];
      double orc, andou, saldo, pips, uso, net;
      bool ok = ComputeBudget(sym, orc, andou, saldo, pips, uso, net);

      if(!ok)
      {
         RectLabel("row" + IntegerToString(i), x, y, w, h, (color)C'40,40,40');
         TextLabel("txt" + IntegerToString(i), x + 4, y + 2,
                   StringFormat("%-8s %7s %7s %7s %6s %7s  %-6s",
                                sym, "-", "-", "-", "-", "-", "s/dados"),
                   InpTextColor);
         y += h;
         continue;
      }

      color  bg;
      string status;
      if(uso >= InpDangerPct)     { bg = (color)C'95,0,0';   status = "ESGOT";  }
      else if(uso >= InpWarnPct)  { bg = (color)C'100,75,0'; status = "APERTA"; }
      else                        { bg = (color)C'0,75,0';   status = "OK";     }

      RectLabel("row" + IntegerToString(i), x, y, w, h, bg);
      TextLabel("txt" + IntegerToString(i), x + 4, y + 2,
                StringFormat("%-8s %7.2f %7.2f %7.2f %+6.2f %7.0f  %-6s",
                             sym, orc, andou, saldo, net, pips, status),
                InpTextColor);
      y += h;
   }

   ChartRedraw(0);
   SE_ExportATR();
}

//+------------------------------------------------------------------+
//| Export: exporta o estado do painel p/ Files/app_state/atr_state.json  |
//| Mesmos numeros do painel (re-roda ComputeBudget, que e barato).  |
//+------------------------------------------------------------------+
void SE_ExportATR()
{
   string rows = "";
   for(int i = 0; i < ArraySize(gSyms); i++)
   {
      string sym = gSyms[i];
      double orc, andou, saldo, pips, uso, net;
      bool ok = ComputeBudget(sym, orc, andou, saldo, pips, uso, net);
      string status = "s/dados";
      if(ok)
      {
         if(uso >= InpDangerPct)     status = "ESGOT";
         else if(uso >= InpWarnPct)  status = "APERTA";
         else                        status = "OK";
      }
      if(rows != "") rows += ",";
      rows += "{\"sym\":\"" + SE_JsonEsc(sym) + "\"" +
              ",\"ok\":" + (ok ? "true" : "false") +
              ",\"orc\":"   + SE_Num(ok ? orc   : 0, 3) +
              ",\"andou\":" + SE_Num(ok ? andou : 0, 3) +
              ",\"saldo\":" + SE_Num(ok ? saldo : 0, 3) +
              ",\"net\":"   + SE_Num(ok ? net   : 0, 3) +
              ",\"pips\":"  + SE_Num(ok ? pips  : 0, 0) +
              ",\"uso\":"   + SE_Num(ok ? uso   : 0, 1) +
              ",\"status\":\"" + status + "\"}";
   }
   string j = "{" + SE_Head() +
              ",\"tf\":\"" + SE_TfName(InpBudgetTF) + "\"" +
              ",\"windows\":\"" + SE_JsonEsc(ArraySize(gWins) > 0 ? InpWindows : IntegerToString(InpSingleWin)) + "\"" +
              ",\"warn_pct\":" + SE_Num(InpWarnPct, 1) +
              ",\"danger_pct\":" + SE_Num(InpDangerPct, 1) +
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
   // marcador de build + lista final: é o jeito de saber, olhando o log de
   // Experts, QUAL .ex5 está rodando e o que ele vai exportar. Sem isto, um
   // .ex5 velho (o repo não é copiado pro MT5 pelo update.sh) e um símbolo
   // que passou no filtro são indistinguíveis pelo painel.
   string lst = "";
   for(int i = 0; i < ArraySize(gSyms); i++) lst += ((i > 0) ? "," : "") + gSyms[i];
   Print("ATR_Orcamento v1.2 (filtro G8+nome) em ", _Symbol, ": ",
         ArraySize(gSyms), " pares -> ", lst);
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
