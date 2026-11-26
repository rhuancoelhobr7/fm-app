//+------------------------------------------------------------------+
//|  OrderBridge.mq5 — EA ponte de execução do FM App (fase 3)         |
//|                                                                  |
//|  Anexar num gráfico qualquer com AutoTrading LIGADO. Ele NÃO      |
//|  opera sozinho: só executa comandos escritos pelo backend em      |
//|  MQL5/Files/app_cmd/order_request.txt e responde em              |
//|  app_cmd/order_result.json.                                      |
//|                                                                  |
//|  Camadas de segurança (regra 3 do CLAUDE.md — nenhuma opcional):  |
//|   (a) dry-run: acao=plan só CALCULA; nada executa sem um comando |
//|       execute separado referenciando o plano.                    |
//|   (b) kill switch: se app_cmd/kill.txt existir, TODO comando é   |
//|       recusado (o backend cria/remove o arquivo; persiste).      |
//|   (c) exposição: recusa executar se já houver mais de            |
//|       InpMaxOpenPairsPerCcy posições em pares da moeda; risco    |
//|       clampado em InpMaxRiskPct.                                 |
//|   (d) confirmação: o app só manda execute após confirmação        |
//|       explícita do usuário.                                      |
//|                                                                  |
//|  Montador: cesta = moeda+direção → pares dela no Market Watch;   |
//|  TP = pips restantes do orçamento ATR (réplica EXATA do          |
//|  ComputeBudget do ATR_Orcamento, TF selecionável), ou só uma     |
//|  fatia deles (tp_pct%, 100 = orçamento inteiro), OU alvo baseado |
//|  na abertura dos pares (tp_mode=open, stop a X pips da abertura, |
//|  take = amplitude × RR), OU um alvo manual (tp_mode=manual).                    |
//|                                                                  |
//|  Tamanho do lote (size_mode), dividido igualmente entre os pares: |
//|   - "risk"  (padrão): risco% da conta — o clássico.              |
//|   - "money": ALVO EM DINHEIRO (target_money). O lote é o que faz  |
//|     a cesta ganhar esse valor SE o TP for atingido; o risco vira  |
//|     consequência (alvo/RR) e continua clampado por InpMaxRiskPct  |
//|     — se o alvo pedido implicar risco maior que o teto, ele é     |
//|     reduzido até caber (o plano devolve target_capped=true).      |
//|                                                                  |
//|  Encurtar o alvo (tp_pct<100) NÃO reduz o risco: o SL segue em   |
//|  alvo/RR e o lote sobe na mesma proporção, então o risco% da      |
//|  cesta é idêntico — muda só quantos pips faltam pro alvo.        |
//|                                                                  |
//|  SL opcional (sl=0): as ordens vão SEM stop loss. O lote continua |
//|  dimensionado pela distância de referência TP/RR — ou seja, o     |
//|  "risco" mostrado no plano vira só referência, a perda real fica  |
//|  ILIMITADA até fechar na mão. As 4 camadas da regra 3 seguem      |
//|  todas ativas (dry-run, kill, exposição, confirmação).           |
//+------------------------------------------------------------------+
#property version   "1.15"
#property description "Ponte de execucao do FM App: le app_cmd/order_request.txt, responde order_result.json"

#include <Trade\Trade.mqh>
#include <StateExport.mqh>     // SE_Num / SE_JsonEsc / SE_Head

input long   InpMagic              = 20260722;  // magic number das ordens do app
input int    InpDeviationPts       = 20;        // desvio máximo (points)
input int    InpMaxPlanAgeSec      = 180;       // validade de um plano (s)
input double InpMaxRiskPct         = 2.0;       // teto de risco% por cesta
input int    InpMaxOpenPairsPerCcy = 2;         // exposição: máx. posições já abertas na moeda
input string InpWindows            = "4,12,26,52,104,156"; // janelas do orçamento (= ATR_Orcamento)

#define CMD_DIR   "app_cmd\\"
#define REQ_FILE  CMD_DIR + "order_request.txt"
#define RES_FILE  "order_result.json"
#define DONE_FILE CMD_DIR + "last_done.txt"
#define KILL_FILE CMD_DIR + "kill.txt"
#define PLAN_FILE CMD_DIR + "current_plan.txt"

string CUR[8] = {"USD","EUR","GBP","JPY","CHF","CAD","AUD","NZD"};
CTrade gTrade;

//---- plano corrente (só o último; execute referencia por id)
#define MAXLEGS 16
string   gPlanId = "";
datetime gPlanTime = 0;
string   gPlanCcy = "", gPlanDir = "";
bool     gPlanUseSL = true;
bool     gPlanUseTP = true;
int      gPlanN = 0;
string   gLegSym[MAXLEGS];
int      gLegSide[MAXLEGS];         // +1 buy, -1 sell
double   gLegLot[MAXLEGS], gLegSL[MAXLEGS], gLegTP[MAXLEGS];

string CleanSym(const string s)
{
   string out = "";
   int len = StringLen(s);
   for(int i = 0; i < len; i++)
   {
      ushort ch = StringGetCharacter(s, i);
      if((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z'))
      {
         if(ch >= 'a' && ch <= 'z') ch = ch - 32;
         out += ShortToString(ch);
      }
   }
   if(StringLen(out) >= 6) return StringSubstr(out, 0, 6);
   return out;
}

//+------------------------------------------------------------------+
//| Réplica EXATA do ComputeBudget do ATR_Orcamento_EXP.mq5 (mesmas  |
//| janelas via InpWindows), com o TF como parâmetro. Fórmula        |
//| intocada — só muda de arquivo.                                   |
//+------------------------------------------------------------------+
int gWins[];
void BuildWindows()
{
   ArrayResize(gWins, 0);
   string parts[];
   int n = StringSplit(InpWindows, ',', parts);
   for(int i = 0; i < n; i++)
   {
      int v = (int)StringToInteger(parts[i]);
      if(v > 0) { int k = ArraySize(gWins); ArrayResize(gWins, k + 1); gWins[k] = v; }
   }
}

bool ComputeBudget(const string sym, ENUM_TIMEFRAMES tf, double &orcPct, double &andouPct,
                   double &saldoPct, double &saldoPips, double &usoPct, double &netPct)
{
   int maxw = 0;
   for(int i = 0; i < ArraySize(gWins); i++) if(gWins[i] > maxw) maxw = gWins[i];
   if(maxw == 0) maxw = 14;
   int need = maxw + 2;

   MqlRates r[];
   ArraySetAsSeries(r, true);
   int got = CopyRates(sym, tf, 0, need, r);
   if(got < 3) return false;

   double price = r[0].close;
   if(price <= 0) return false;

   double point  = SymbolInfoDouble(sym, SYMBOL_POINT);
   int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double pip    = point;
   if(digits == 3 || digits == 5) pip = point * 10.0;
   if(pip <= 0) pip = (point > 0) ? point : 0.0001;

   double wkOpen = r[0].open, wkHigh = r[0].high, wkLow = r[0].low;
   if(wkOpen <= 0) return false;
   andouPct = (wkHigh - wkLow) / wkOpen * 100.0;
   netPct   = (price - wkOpen) / wkOpen * 100.0;

   double sumPct = 0; int cnt = 0;
   for(int k = 0; k < ArraySize(gWins); k++)
   {
      int w = gWins[k];
      if(got < w + 2) continue;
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
   if(cnt == 0) return false;

   orcPct    = sumPct / cnt;
   saldoPct  = orcPct - andouPct;
   if(saldoPct < 0) saldoPct = 0;
   usoPct    = (orcPct > 0) ? andouPct / orcPct * 100.0 : 0;
   saldoPips = (saldoPct / 100.0 * price) / pip;
   return true;
}

//+------------------------------------------------------------------+
//| Infra: request key=valor, result JSON atômico, kill, last id     |
//+------------------------------------------------------------------+
string gReqKeys[], gReqVals[];

bool ReadRequest()
{
   int h = FileOpen(REQ_FILE, FILE_READ | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE) return false;
   ArrayResize(gReqKeys, 0); ArrayResize(gReqVals, 0);
   while(!FileIsEnding(h))
   {
      string line = FileReadString(h);
      int eq = StringFind(line, "=");
      if(eq <= 0) continue;
      int n = ArraySize(gReqKeys);
      ArrayResize(gReqKeys, n + 1); ArrayResize(gReqVals, n + 1);
      gReqKeys[n] = StringSubstr(line, 0, eq);
      gReqVals[n] = StringSubstr(line, eq + 1);
   }
   FileClose(h);
   return ArraySize(gReqKeys) > 0;
}

string Req(const string key, const string def = "")
{
   for(int i = 0; i < ArraySize(gReqKeys); i++)
      if(gReqKeys[i] == key) return gReqVals[i];
   return def;
}

void WriteResult(const string json)
{
   string tmp = CMD_DIR + RES_FILE + ".tmp";
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   FileWriteString(h, json);
   FileClose(h);
   FileMove(tmp, 0, CMD_DIR + RES_FILE, FILE_REWRITE);
}

string LastDone()
{
   int h = FileOpen(DONE_FILE, FILE_READ | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE) return "";
   string s = FileReadString(h);
   FileClose(h);
   return s;
}

void SetDone(const string id)
{
   int h = FileOpen(DONE_FILE, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h != INVALID_HANDLE) { FileWriteString(h, id); FileClose(h); }
}

void ClearPlan()
{
   gPlanId = "";
   gPlanTime = 0;
   gPlanN = 0;
   if(FileIsExist(PLAN_FILE)) FileDelete(PLAN_FILE);
}

// Persiste o plano corrente em app_cmd/current_plan.txt para sobreviver a
// reinicializacoes do EA (troca de timeframe, alteracao de inputs, restart).
void SavePlan()
{
   string tmp = PLAN_FILE + ".tmp";
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   FileWriteString(h, "id=" + gPlanId + "\n");
   FileWriteString(h, "time=" + IntegerToString((long)gPlanTime) + "\n");
   FileWriteString(h, "ccy=" + gPlanCcy + "\n");
   FileWriteString(h, "dir=" + gPlanDir + "\n");
   FileWriteString(h, "use_sl=" + (gPlanUseSL ? "1" : "0") + "\n");
   FileWriteString(h, "use_tp=" + (gPlanUseTP ? "1" : "0") + "\n");
   FileWriteString(h, "n=" + IntegerToString(gPlanN) + "\n");
   for(int i = 0; i < gPlanN; i++)
   {
      FileWriteString(h, "leg=" + gLegSym[i] + "|" + IntegerToString(gLegSide[i]) + "|" +
                         DoubleToString(gLegLot[i], 8) + "|" +
                         DoubleToString(gLegSL[i], 8) + "|" +
                         DoubleToString(gLegTP[i], 8) + "\n");
   }
   FileClose(h);
   FileMove(tmp, 0, PLAN_FILE, FILE_REWRITE);
}

bool LoadPlan()
{
   int h = FileOpen(PLAN_FILE, FILE_READ | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE) return false;
   string pid = "", ccy = "", dir = "";
   datetime ptime = 0;
   bool useSL = true, useTP = true;
   int expectedN = 0, loadedN = 0;
   while(!FileIsEnding(h))
   {
      string line = FileReadString(h);
      int eq = StringFind(line, "=");
      if(eq <= 0) continue;
      string k = StringSubstr(line, 0, eq);
      string v = StringSubstr(line, eq + 1);
      if(k == "id")          pid = v;
      else if(k == "time")   ptime = (datetime)StringToInteger(v);
      else if(k == "ccy")    ccy = v;
      else if(k == "dir")    dir = v;
      else if(k == "use_sl") useSL = (v != "0");
      else if(k == "use_tp") useTP = (v != "0");
      else if(k == "n")      expectedN = (int)StringToInteger(v);
      else if(k == "leg" && loadedN < MAXLEGS)
      {
         string parts[];
         if(StringSplit(v, '|', parts) >= 5)
         {
            gLegSym[loadedN]  = parts[0];
            gLegSide[loadedN] = (int)StringToInteger(parts[1]);
            gLegLot[loadedN]  = StringToDouble(parts[2]);
            gLegSL[loadedN]   = StringToDouble(parts[3]);
            gLegTP[loadedN]   = StringToDouble(parts[4]);
            loadedN++;
         }
      }
   }
   FileClose(h);
   if(pid == "" || expectedN <= 0 || expectedN > MAXLEGS || loadedN != expectedN)
   {
      ClearPlan();
      return false;
   }
   gPlanId = pid; gPlanTime = ptime; gPlanCcy = ccy; gPlanDir = dir;
   gPlanUseSL = useSL; gPlanUseTP = useTP; gPlanN = loadedN;
   return true;
}

bool KillOn() { return FileIsExist(KILL_FILE); }

void Fail(const string id, const string stage, const string msg)
{
   WriteResult("{" + SE_Head() + ",\"id\":\"" + SE_JsonEsc(id) + "\",\"ok\":false" +
               ",\"stage\":\"" + stage + "\",\"kill\":" + (KillOn() ? "true" : "false") +
               ",\"error\":\"" + SE_JsonEsc(msg) + "\"}");
}

//+------------------------------------------------------------------+
//| Universo negociável: par G8 x G8 E marcado como forex pelo broker.|
//| Único ponto que responde "o app pode tocar neste símbolo?" — os   |
//| quatro caminhos que chegam numa ordem passam por aqui. Cripto     |
//| (BTCJPY), metal (XAUUSD), índice e ação nunca passam.             |
//| Espelha day.CCY8/pair_currencies do backend.                      |
//+------------------------------------------------------------------+
bool IsFxG8(const string sym, int &bi, int &qi)
{
   bi = -1; qi = -1;
   long mode = 0;
   if(!SymbolInfoInteger(sym, SYMBOL_TRADE_CALC_MODE, mode)) return false;
   // só forex; cripto/CFD/futuro têm calc mode próprio
   if(mode != SYMBOL_CALC_MODE_FOREX && mode != SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE)
      return false;
   string b = SymbolInfoString(sym, SYMBOL_CURRENCY_BASE);
   string q = SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT);
   for(int c = 0; c < 8; c++) { if(CUR[c] == b) bi = c; if(CUR[c] == q) qi = c; }
   return (bi >= 0 && qi >= 0 && bi != qi);
}

//+------------------------------------------------------------------+
//| Pares da moeda no Market Watch (G8 x G8, dedup)                  |
//+------------------------------------------------------------------+
int BuildPairs(const string ccy, string &syms[], int &sides[], const string dir, const string reqPairs = "")
{
   string wanted[];
   int numWanted = 0;
   if(reqPairs != "" && reqPairs != "all")
      numWanted = StringSplit(reqPairs, ',', wanted);

   ArrayResize(syms, 0); ArrayResize(sides, 0);
   bool seen[64];
   for(int s = 0; s < 64; s++) seen[s] = false;
   int total = SymbolsTotal(false);
   for(int s = 0; s < total; s++)
   {
      string sym = SymbolName(s, false);
      int bi, qi;
      if(!IsFxG8(sym, bi, qi)) continue;
      string b = SymbolInfoString(sym, SYMBOL_CURRENCY_BASE);
      string q = SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT);
      if(b != ccy && q != ccy) continue;

      if(numWanted > 0)
      {
         bool match = false;
         for(int w = 0; w < numWanted; w++)
         {
            if(sym == wanted[w] || CleanSym(sym) == CleanSym(wanted[w]))
            {
               match = true;
               break;
            }
         }
         if(!match) continue;
      }

      int key = (bi < qi) ? bi * 8 + qi : qi * 8 + bi;
      if(seen[key]) continue;
      if(!SymbolSelect(sym, true)) continue;
      seen[key] = true;
      int n = ArraySize(syms);
      ArrayResize(syms, n + 1); ArrayResize(sides, n + 1);
      syms[n] = sym;
      // vender NZD: NZD base => sell; NZD quote => buy (e vice-versa)
      int want = (dir == "sell") ? -1 : 1;
      sides[n] = (b == ccy) ? want : -want;
   }
   return ArraySize(syms);
}

int OpenPairsOfCcy(const string ccy)
{
   int n = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      string sym = PositionGetString(POSITION_SYMBOL);
      int bi, qi;
      // um BTCJPY/XAUUSD aberto não é par da moeda: sem isto ele sozinho
      // podia estourar InpMaxOpenPairsPerCcy e barrar uma cesta legítima
      if(!IsFxG8(sym, bi, qi)) continue;
      if(CUR[bi] == ccy || CUR[qi] == ccy) n++;
   }
   return n;
}

double NormalizeLot(const string sym, double lot)
{
   double mn = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double mx = SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX);
   double st = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
   if(st > 0) lot = MathFloor(lot / st) * st;
   if(lot < mn) return 0.0;          // risco não comporta nem o lote mínimo
   if(lot > mx) lot = mx;
   return lot;
}

//+------------------------------------------------------------------+
//| plan: monta a cesta (dry-run) e guarda como plano corrente        |
//+------------------------------------------------------------------+
ENUM_TIMEFRAMES ParseSlTf(const string s)
{
   if(s == "M5")  return PERIOD_M5;
   if(s == "M15") return PERIOD_M15;
   if(s == "M30") return PERIOD_M30;
   if(s == "H4")  return PERIOD_H4;
   if(s == "D1")  return PERIOD_D1;
   return PERIOD_H1;
}

bool ComputeRollingAtrSL(const string sym, ENUM_TIMEFRAMES slTf, int slPeriod, double slMult, double &slPips)
{
   slPips = 0.0;
   int period = MathMax(2, slPeriod);
   double mult = (slMult > 0.0) ? slMult : 1.0;
   int needBars = period * 3 + 10;

   MqlRates r[];
   ArraySetAsSeries(r, false);
   int got = CopyRates(sym, slTf, 0, needBars, r);
   if(got < 3) return false;

   int closedEnd = got - 2;
   int trCount = closedEnd;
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

   double point  = SymbolInfoDouble(sym, SYMBOL_POINT);
   int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double pip    = (digits == 3 || digits == 5) ? point * 10.0 : point;
   if(pip <= 0.0) pip = (point > 0.0) ? point : 0.0001;

   slPips = (atr * mult) / pip;
   return (slPips > 0.0);
}

void DoPlan(const string id)
{
   string ccy = Req("ccy"), dir = Req("dir");
   double rr = StringToDouble(Req("rr", "2"));
   double riskPct = StringToDouble(Req("risk_pct", "1"));
   ENUM_TIMEFRAMES tf = (Req("tf", "D1") == "W1") ? PERIOD_W1 : PERIOD_D1;
   bool   useSL    = (Req("sl", "1") != "0");        // sl=0 → ordens SEM stop loss
   string slMode   = Req("sl_mode", useSL ? "rr" : "off"); // rr | atr | off
   if(slMode == "off") useSL = false;
   if(!useSL) slMode = "off";
   ENUM_TIMEFRAMES slTf = ParseSlTf(Req("sl_tf", "H1"));
   int    slPeriod = (int)StringToInteger(Req("sl_period", "14"));
   double slMult   = StringToDouble(Req("sl_mult", "1.5"));
   bool   useTP    = (Req("tp", "1") != "0" && Req("use_tp", "1") != "0");  // tp=0 → ordens SEM take profit
   string reqPairs = Req("pairs", "");
   string tpMode   = Req("tp_mode", "atr");          // atr = orçamento | open = abertura | manual = pips fixos | rr = SL*RR
   if(tpMode == "opening") tpMode = "open";
   double openOffset = StringToDouble(Req("open_offset", "0")); // pips de folga além da abertura
   double tpManual = StringToDouble(Req("tp_pips", "0"));
   double tpPct    = StringToDouble(Req("tp_pct", "100"));   // fatia do orçamento (100 = tudo)
   string sizeMode = Req("size_mode", "risk");       // risk = % da conta | money = alvo em $
   double tgtMoney = StringToDouble(Req("target_money", "0"));
   bool   byMoney  = (sizeMode == "money");
   bool okCcy = false;
   for(int c = 0; c < 8; c++) if(CUR[c] == ccy) okCcy = true;
   if(!okCcy || (dir != "buy" && dir != "sell")) { Fail(id, "plan", "ccy/dir inválidos"); return; }
   if(rr < 0.5 || rr > 10) { Fail(id, "plan", "RR fora de 0.5..10"); return; }
   if(sizeMode != "risk" && sizeMode != "money") { Fail(id, "plan", "size_mode inválido"); return; }
   if(!byMoney && riskPct <= 0) { Fail(id, "plan", "risco <= 0"); return; }
   if(byMoney && (tgtMoney < 1 || tgtMoney > 1000000))
   { Fail(id, "plan", "alvo em dinheiro fora de 1..1000000"); return; }
   if(riskPct > InpMaxRiskPct) riskPct = InpMaxRiskPct;   // camada (c): teto
   if(slMode != "rr" && slMode != "atr" && slMode != "off") { Fail(id, "plan", "sl_mode inválido"); return; }
   if(slMode == "atr" && (slPeriod < 2 || slPeriod > 100 || slMult < 0.2 || slMult > 10.0))
   { Fail(id, "plan", "parâmetros de SL ATR fora do intervalo"); return; }
   if(tpMode != "atr" && tpMode != "manual" && tpMode != "open" && tpMode != "rr") { Fail(id, "plan", "tp_mode inválido"); return; }
   if(tpMode == "rr" && slMode != "atr") { Fail(id, "plan", "tp_mode=rr requer sl_mode=atr"); return; }
   if(tpMode == "manual" && (tpManual < 1 || tpManual > 20000))
   { Fail(id, "plan", "alvo manual fora de 1..20000 pips"); return; }
   if(tpMode == "atr" && (tpPct < 1 || tpPct > 500))
   { Fail(id, "plan", "% do orçamento fora de 1..500"); return; }
   if(tpMode == "open" && (openOffset < -50 || openOffset > 200))
   { Fail(id, "plan", "offset da abertura fora de -50..200 pips"); return; }

   string syms[]; int sides[];
   int n = BuildPairs(ccy, syms, sides, dir, reqPairs);
   if(n < 1)
   {
      Fail(id, "plan", (reqPairs != "" && reqPairs != "all")
                       ? "nenhum par selecionado no Market Watch"
                       : ("menos de 1 par de " + ccy + " no Market Watch"));
      return;
   }

   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0) { Fail(id, "plan", "equity indisponível"); return; }

   // camada (c) no modo "alvo em $": o risco que ele implica é alvo/RR, então o
   // alvo cai até esse risco caber em InpMaxRiskPct (nunca o contrário).
   bool tgtCapped = false;
   if(byMoney)
   {
      double maxRisk = equity * InpMaxRiskPct / 100.0;
      if(tgtMoney / rr > maxRisk) { tgtMoney = maxRisk * rr; tgtCapped = true; }
   }

   // 1a passada: alvo de cada par (fatia do orçamento ATR restante, abertura ou pips manuais)
   double tpPips[];       ArrayResize(tpPips, n);
   double budPips[];      ArrayResize(budPips, n);      // orçamento cheio ou pips da abertura
   double slPipsLeg[];    ArrayResize(slPipsLeg, n);
   double openPriceLeg[]; ArrayResize(openPriceLeg, n);
   bool   okB[];          ArrayResize(okB, n);
   string why[];          ArrayResize(why, n);
   int valid = 0;
   for(int i = 0; i < n; i++)
   {
      budPips[i] = 0;
      openPriceLeg[i] = 0;
      slPipsLeg[i] = 0;
      if(slMode == "atr")
      {
         double atrSl = 0.0;
         if(!ComputeRollingAtrSL(syms[i], slTf, slPeriod, slMult, atrSl) || atrSl < 1.0)
         { okB[i] = false; why[i] = "sem dados ATR SL"; continue; }
         slPipsLeg[i] = atrSl;
      }

      if(tpMode == "rr")
      {
         okB[i] = true;
         tpPips[i] = slPipsLeg[i] * rr;
         valid++;
         continue;
      }
      if(tpMode == "manual")
      {
         // sem orçamento: só exige preço vivo pro par
         if(SymbolInfoDouble(syms[i], SYMBOL_BID) <= 0)
         { okB[i] = false; why[i] = "sem preço"; continue; }
         okB[i] = true; tpPips[i] = tpManual;
         if(slMode != "atr") slPipsLeg[i] = tpManual / rr;
         valid++;
         continue;
      }
      if(tpMode == "open")
      {
         // modo abertura: stop colocado próximo à abertura da barra (D1/W1)
         // e o take é rr * amplitude (slPips)
         string sym = syms[i];
         double point  = SymbolInfoDouble(sym, SYMBOL_POINT);
         int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
         double pip    = (digits == 3 || digits == 5) ? point * 10.0 : point;
         if(pip <= 0) pip = (point > 0) ? point : 0.0001;

         MqlRates r[];
         ArraySetAsSeries(r, true);
         int got = CopyRates(sym, tf, 0, 1, r);
         if(got < 1) { okB[i] = false; why[i] = "sem histórico"; continue; }
         double op = r[0].open;
         if(op <= 0) { okB[i] = false; why[i] = "abertura inválida"; continue; }
         openPriceLeg[i] = op;

         double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
         double bid = SymbolInfoDouble(sym, SYMBOL_BID);
         double curPrice = (sides[i] > 0) ? ask : bid;
         if(curPrice <= 0) { okB[i] = false; why[i] = "sem preço"; continue; }

         // sides[i] > 0 é BUY: stop fica abaixo da abertura (op - openOffset*pip)
         // sides[i] < 0 é SELL: stop fica acima da abertura (op + openOffset*pip)
         double slPrice = (sides[i] > 0) ? (op - openOffset * pip)
                                         : (op + openOffset * pip);
         double slP = (sides[i] > 0) ? (curPrice - slPrice) / pip
                                     : (slPrice - curPrice) / pip;

         if(slP < 5.0)
         {
            okB[i] = false;
            why[i] = (slP <= 0) ? "preço contra abertura" : "stop curto demais (<5p)";
            continue;
         }

         slPipsLeg[i] = slP;
         tpPips[i]    = slP * rr;   // take = amplitude (stop) * rr (1x -> 1:1, 2x -> 2:1)
         budPips[i]   = MathAbs(curPrice - op) / pip; // pips que andou da abertura
         okB[i] = true;
         valid++;
         continue;
      }
      double orc, andou, saldo, pips, uso, net;
      okB[i] = ComputeBudget(syms[i], tf, orc, andou, saldo, pips, uso, net);
      if(!okB[i]) { why[i] = "sem dados"; continue; }
      if(pips < 5) { okB[i] = false; why[i] = "orçamento esgotado"; continue; }
      budPips[i] = pips;
      tpPips[i]  = pips * tpPct / 100.0;            // só a fatia pedida do saldo
      if(tpPips[i] < 1) { okB[i] = false; why[i] = "alvo curto demais"; continue; }
      if(slMode != "atr") slPipsLeg[i] = tpPips[i] / rr;
      valid++;
   }
   if(valid == 0)
   {
      Fail(id, "plan", tpMode == "manual" ? "nenhum par com preço" :
                       (tpMode == "rr" ? "nenhum par com dados ATR SL" :
                       (tpMode == "open" ? "nenhum par com preço a favor da abertura (mín. 5p)"
                                         : "nenhum par com orçamento válido")));
      return;
   }

   double riskLeg = equity * riskPct / 100.0 / valid;   // modo "risk"
   double tgtLeg  = tgtMoney / valid;                   // modo "money"

   gPlanN = 0;
   string legs = "", skipped = "";
   double riskTotal = 0, tgtTotal = 0;
   for(int i = 0; i < n && gPlanN < MAXLEGS; i++)
   {
      if(!okB[i])
      {
         if(skipped != "") skipped += ",";
         skipped += "{\"sym\":\"" + SE_JsonEsc(syms[i]) + "\",\"reason\":\"" + SE_JsonEsc(why[i]) + "\"}";
         continue;
      }
      string sym = syms[i];
      double point = SymbolInfoDouble(sym, SYMBOL_POINT);
      int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      double pip = (digits == 3 || digits == 5) ? point * 10.0 : point;
      double tickVal = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE);
      double tickSz  = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE);
      if(tickVal <= 0 || tickSz <= 0 || pip <= 0)
      {
         if(skipped != "") skipped += ",";
         skipped += "{\"sym\":\"" + SE_JsonEsc(sym) + "\",\"reason\":\"sem tick value\"}";
         continue;
      }
      double pipValue = tickVal * (pip / tickSz);        // $ por pip por 1.0 lote
      // distância do stop; sem SL ela vira só a referência que dimensiona o lote
      double slPips = slPipsLeg[i];
      // "money": o lote é o que faz esta perna ganhar tgtLeg no alvo.
      // "risk":  o lote é o que faz esta perna perder riskLeg no stop.
      double lot = NormalizeLot(sym, byMoney ? tgtLeg  / (tpPips[i] * pipValue)
                                             : riskLeg / (slPips   * pipValue));
      if(lot <= 0)
      {
         if(skipped != "") skipped += ",";
         skipped += "{\"sym\":\"" + SE_JsonEsc(sym) + "\",\"reason\":\"" +
                    (byMoney ? "alvo" : "risco") + " menor que lote mínimo\"}";
         continue;
      }
      double ask = SymbolInfoDouble(sym, SYMBOL_ASK), bid = SymbolInfoDouble(sym, SYMBOL_BID);
      double price = (sides[i] > 0) ? ask : bid;
      double sl = (sides[i] > 0) ? price - slPips * pip : price + slPips * pip;
      double tp = (sides[i] > 0) ? price + tpPips[i] * pip : price - tpPips[i] * pip;
      sl = NormalizeDouble(sl, digits); tp = NormalizeDouble(tp, digits);
      if(!useSL) sl = 0.0;                               // 0 = ordem sem stop loss
      if(!useTP) tp = 0.0;                               // 0 = ordem sem take profit
      double riskMoney = lot * slPips   * pipValue;
      double tpMoney   = lot * tpPips[i] * pipValue;    // ganho se o alvo bater
      riskTotal += riskMoney;
      tgtTotal  += tpMoney;

      gLegSym[gPlanN] = sym; gLegSide[gPlanN] = sides[i];
      gLegLot[gPlanN] = lot; gLegSL[gPlanN] = sl; gLegTP[gPlanN] = tp;
      gPlanN++;

      if(legs != "") legs += ",";
      legs += "{\"sym\":\"" + SE_JsonEsc(sym) + "\"" +
              ",\"side\":\"" + (sides[i] > 0 ? "buy" : "sell") + "\"" +
              ",\"lot\":" + SE_Num(lot, 2) +
              ",\"price\":" + SE_Num(price, digits) +
              ",\"sl\":" + SE_Num(sl, digits) +
              ",\"tp\":" + SE_Num(tp, digits) +
              ",\"tp_pips\":" + SE_Num(tpPips[i], 0) +
              ",\"budget_pips\":" + SE_Num(budPips[i], 0) +
              ",\"open_price\":" + SE_Num(openPriceLeg[i], digits) +
              ",\"sl_pips\":" + SE_Num(useSL ? slPips : 0.0, 0) +
              ",\"ref_sl_pips\":" + SE_Num(slPips, 0) +
              ",\"risk_money\":" + SE_Num(riskMoney, 2) +
              ",\"tp_money\":" + SE_Num(tpMoney, 2) + "}";
   }
   if(gPlanN == 0) { Fail(id, "plan", "nenhuma perna executável (lotes abaixo do mínimo?)"); return; }

   gPlanId = id; gPlanTime = TimeCurrent(); gPlanCcy = ccy; gPlanDir = dir; gPlanUseSL = useSL; gPlanUseTP = useTP;
   SavePlan();

   WriteResult("{" + SE_Head() + ",\"id\":\"" + SE_JsonEsc(id) + "\",\"ok\":true,\"stage\":\"plan\"" +
               ",\"kill\":" + (KillOn() ? "true" : "false") +
               ",\"plan\":{\"plan_id\":\"" + SE_JsonEsc(id) + "\"" +
               ",\"ccy\":\"" + ccy + "\",\"dir\":\"" + dir + "\"" +
               // no modo "money" o risco% não foi pedido: sai o que o alvo produziu
               ",\"rr\":" + SE_Num(rr, 2) +
               ",\"risk_pct\":" + SE_Num(byMoney ? riskTotal / equity * 100.0 : riskPct, 2) +
               ",\"size_mode\":\"" + sizeMode + "\"" +
               ",\"target_money\":" + SE_Num(byMoney ? tgtMoney : 0.0, 2) +
               ",\"target_capped\":" + (tgtCapped ? "true" : "false") +
               ",\"target_total\":" + SE_Num(tgtTotal, 2) +
               ",\"tf\":\"" + SE_TfName(tf) + "\"" +
               ",\"use_sl\":" + (useSL ? "true" : "false") +
               ",\"sl_mode\":\"" + slMode + "\"" +
               ",\"sl_tf\":\"" + SE_TfName(slTf) + "\"" +
               ",\"sl_period\":" + IntegerToString(slPeriod) +
               ",\"sl_mult\":" + SE_Num(slMult, 2) +
               ",\"use_tp\":" + (useTP ? "true" : "false") +
               ",\"tp_mode\":\"" + tpMode + "\"" +
               ",\"open_offset\":" + SE_Num(openOffset, 1) +
               ",\"tp_pips_manual\":" + SE_Num(tpMode == "manual" ? tpManual : 0.0, 0) +
               ",\"tp_pct\":" + SE_Num(tpMode == "manual" ? 100.0 : tpPct, 1) +
               ",\"pairs\":\"" + SE_JsonEsc(reqPairs) + "\"" +
               ",\"equity\":" + SE_Num(equity, 2) +
               ",\"risk_total\":" + SE_Num(riskTotal, 2) +
               ",\"open_pairs_ccy\":" + IntegerToString(OpenPairsOfCcy(ccy)) +
               ",\"legs\":[" + legs + "],\"skipped\":[" + skipped + "]}}");
}

//+------------------------------------------------------------------+
//| execute: dispara o plano corrente (após confirmação no app)       |
//+------------------------------------------------------------------+
void DoExecute(const string id)
{
   if(gPlanId == "") LoadPlan();
   string pid = Req("plan_id");
   if(pid == "" || pid != gPlanId) { Fail(id, "execute", "plano desconhecido/expirado — monte de novo"); return; }
   if(TimeCurrent() - gPlanTime > InpMaxPlanAgeSec) { ClearPlan(); Fail(id, "execute", "plano velho demais — monte de novo"); return; }
   // camada (c): exposição por moeda
   int openPairs = OpenPairsOfCcy(gPlanCcy);
   if(openPairs > InpMaxOpenPairsPerCcy)
   { Fail(id, "execute", StringFormat("exposição: já há %d posições em pares de %s (máx %d)",
                                      openPairs, gPlanCcy, InpMaxOpenPairsPerCcy)); return; }
   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)) { Fail(id, "execute", "AutoTrading desligado no terminal"); return; }
   // trava final: revalida CADA perna imediatamente antes de mandar ordem.
   // BuildPairs já filtrou na montagem, mas é aqui que a ordem nasce — e é
   // tudo ou nada: plano com não-FX dentro está corrompido, não executa em
   // parte. Nenhum símbolo fora do universo vira ordem por caminho nenhum.
   for(int i = 0; i < gPlanN; i++)
   {
      int bi, qi;
      if(!IsFxG8(gLegSym[i], bi, qi))
      { Fail(id, "execute", "perna fora do universo FX G8: " + gLegSym[i]); return; }
   }

   gTrade.SetExpertMagicNumber(InpMagic);
   gTrade.SetDeviationInPoints(InpDeviationPts);
   string fills = "";
   int okCount = 0;
   for(int i = 0; i < gPlanN; i++)
   {
      bool ok;
      string comment = "FMAPP:" + gPlanCcy + (gPlanDir == "sell" ? "-" : "+");
      if(gLegSide[i] > 0) ok = gTrade.Buy(gLegLot[i], gLegSym[i], 0, gLegSL[i], gLegTP[i], comment);
      else                ok = gTrade.Sell(gLegLot[i], gLegSym[i], 0, gLegSL[i], gLegTP[i], comment);
      uint rc = gTrade.ResultRetcode();
      if(ok) okCount++;
      if(fills != "") fills += ",";
      fills += "{\"sym\":\"" + SE_JsonEsc(gLegSym[i]) + "\",\"ok\":" + (ok ? "true" : "false") +
               ",\"retcode\":" + IntegerToString(rc) +
               ",\"ticket\":" + IntegerToString((long)gTrade.ResultOrder()) +
               ",\"price\":" + SE_Num(gTrade.ResultPrice(), 5) + "}";
   }
   string oldPlan = gPlanId;
   ClearPlan();   // plano consumido: nunca executa duas vezes
   WriteResult("{" + SE_Head() + ",\"id\":\"" + SE_JsonEsc(id) + "\",\"ok\":" + (okCount > 0 ? "true" : "false") +
               ",\"stage\":\"executed\",\"kill\":false" +
               ",\"plan_id\":\"" + SE_JsonEsc(oldPlan) + "\"" +
               ",\"use_sl\":" + (gPlanUseSL ? "true" : "false") +
               ",\"use_tp\":" + (gPlanUseTP ? "true" : "false") +
               ",\"filled\":" + IntegerToString(okCount) + ",\"total\":" + IntegerToString(gPlanN) +
               ",\"fills\":[" + fills + "]}");
}

//+------------------------------------------------------------------+
//| close_basket: fecha as posições DO APP (magic) em pares da moeda |
//+------------------------------------------------------------------+
void DoClose(const string id)
{
   string ccy = Req("ccy");
   gTrade.SetExpertMagicNumber(InpMagic);
   gTrade.SetDeviationInPoints(InpDeviationPts);
   int closed = 0, failed = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;   // só ordens do app
      string sym = PositionGetString(POSITION_SYMBOL);
      int bi, qi;
      if(!IsFxG8(sym, bi, qi)) continue;                             // e só FX G8
      if(CUR[bi] != ccy && CUR[qi] != ccy) continue;
      if(gTrade.PositionClose(t)) closed++; else failed++;
   }
   WriteResult("{" + SE_Head() + ",\"id\":\"" + SE_JsonEsc(id) + "\",\"ok\":" + (failed == 0 ? "true" : "false") +
               ",\"stage\":\"closed\",\"kill\":false" +
               ",\"ccy\":\"" + SE_JsonEsc(ccy) + "\"" +
               ",\"closed\":" + IntegerToString(closed) + ",\"failed\":" + IntegerToString(failed) + "}");
}

//+------------------------------------------------------------------+
void OnTimer()
{
   if(!ReadRequest()) return;
   string id = Req("id");
   if(id == "" || id == LastDone()) return;
   SetDone(id);                       // marca ANTES: nunca reprocessa em erro

   string action = Req("action");
   if(KillOn()) { Fail(id, action, "KILL SWITCH ativo"); return; }
   if(action == "plan")            DoPlan(id);
   else if(action == "execute")    DoExecute(id);
   else if(action == "close_basket") DoClose(id);
   else Fail(id, action, "ação desconhecida");
}

int OnInit()
{
   BuildWindows();
   LoadPlan();
   EventSetTimer(1);
   Print("OrderBridge: pronto. Aguardando comandos em MQL5/Files/app_cmd/.");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason) { EventKillTimer(); }
