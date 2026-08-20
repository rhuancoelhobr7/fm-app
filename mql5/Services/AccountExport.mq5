//+------------------------------------------------------------------+
//|  AccountExport.mq5 — serviço de export da conta p/ o FM App        |
//|                                                                  |
//|  Roda como SERVIÇO do MT5 (Navegador > Serviços > Adicionar),    |
//|  sem precisar de gráfico. Escreve account_state.json (conta,     |
//|  posições abertas e fechamentos do dia) em MQL5/Files/app_state/ |
//|  no mesmo padrão atômico dos indicadores _EXP.                   |
//|                                                                  |
//|  SOMENTE LEITURA: nenhuma função de ordem aqui (regra 2 do       |
//|  CLAUDE.md). Substitui a lib Python MetaTrader5 (só-Windows)     |
//|  quando o backend roda em Linux.                                 |
//+------------------------------------------------------------------+
#property service
#property version   "1.00"
#property description "Exporta conta/posicoes/fechados p/ app_state/ (account_state + history_state)"

#include <StateExport.mqh>

input int InpPeriodSec       = 1;     // conta/posicoes: intervalo entre exports (s)
input int InpHistorySec      = 60;    // historico: intervalo entre CONFERENCIAS (s)
input int InpHistoryDays     = 0;     // historico: 0 = TUDO que o terminal tem
input int InpHistoryMaxDeals = 20000; // teto de deals no arquivo (os mais recentes)

//--- dirty check do historico: so regrava quando a historia MUDA. Sem isto
//    seriam ~2 MB reescritos a cada minuto por nada; com isto, historia
//    parada = zero escrita (ver docs/ECOSSISTEMA.md §3.1).
int   gHistTotal = -1;
ulong gHistLast  = 0;

//+------------------------------------------------------------------+
//| DEAL_TYPE -> nome curto. O que nao conhecemos vira "other", e o  |
//| backend ainda assim SOMA o dinheiro dele: senao a conferencia do |
//| saldo nao fecharia num tipo de lancamento que eu nao previ.      |
//+------------------------------------------------------------------+
string DealKind(const long dtype)
{
   switch((int)dtype)
   {
      case DEAL_TYPE_BUY:                      return "buy";
      case DEAL_TYPE_SELL:                     return "sell";
      case DEAL_TYPE_BALANCE:                  return "balance";
      case DEAL_TYPE_CREDIT:                   return "credit";
      case DEAL_TYPE_CHARGE:                   return "charge";
      case DEAL_TYPE_CORRECTION:               return "correction";
      case DEAL_TYPE_BONUS:                    return "bonus";
      case DEAL_TYPE_COMMISSION:               return "commission";
      case DEAL_TYPE_COMMISSION_DAILY:         return "commission";
      case DEAL_TYPE_COMMISSION_MONTHLY:       return "commission";
      case DEAL_TYPE_COMMISSION_AGENT_DAILY:   return "commission";
      case DEAL_TYPE_COMMISSION_AGENT_MONTHLY: return "commission";
      case DEAL_TYPE_INTEREST:                 return "interest";
      case DEAL_TYPE_BUY_CANCELED:             return "buy_canceled";
      case DEAL_TYPE_SELL_CANCELED:            return "sell_canceled";
   }
   return "other";
}

//--- DEAL_ENTRY -> nome curto (so faz sentido em deal de trade)
string DealEntry(const long e)
{
   switch((int)e)
   {
      case DEAL_ENTRY_IN:     return "in";
      case DEAL_ENTRY_OUT:    return "out";
      case DEAL_ENTRY_INOUT:  return "inout";
      case DEAL_ENTRY_OUT_BY: return "out_by";
      case DEAL_ENTRY_STATE:  return "state";
   }
   return "";
}

//--- dinheiro de um deal: as quatro pontas, sempre juntas
double DealMoney(const ulong t)
{
   return HistoryDealGetDouble(t, DEAL_PROFIT) +
          HistoryDealGetDouble(t, DEAL_COMMISSION) +
          HistoryDealGetDouble(t, DEAL_SWAP) +
          HistoryDealGetDouble(t, DEAL_FEE);
}

//+------------------------------------------------------------------+
string PositionsJson()
{
   string body = "";
   int total = PositionsTotal();
   for(int i = 0; i < total; i++)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(body != "") body += ",";
      body += "{\"ticket\":" + IntegerToString((long)ticket) +
              ",\"symbol\":\"" + SE_JsonEsc(PositionGetString(POSITION_SYMBOL)) + "\"" +
              ",\"type\":\"" + (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? "buy" : "sell") + "\"" +
              ",\"volume\":" + SE_Num(PositionGetDouble(POSITION_VOLUME), 2) +
              ",\"price_open\":" + SE_Num(PositionGetDouble(POSITION_PRICE_OPEN), 5) +
              ",\"price_current\":" + SE_Num(PositionGetDouble(POSITION_PRICE_CURRENT), 5) +
              ",\"sl\":" + SE_Num(PositionGetDouble(POSITION_SL), 5) +
              ",\"tp\":" + SE_Num(PositionGetDouble(POSITION_TP), 5) +
              ",\"profit\":" + SE_Num(PositionGetDouble(POSITION_PROFIT), 2) +
              ",\"time\":" + IntegerToString(PositionGetInteger(POSITION_TIME)) + "}";
   }
   return body;
}

//+------------------------------------------------------------------+
//| Fechamentos de hoje (meia-noite do servidor em diante). O deal   |
//| de saída tem o sentido OPOSTO ao da posição original; profit já  |
//| inclui comissão, swap e taxa (paridade com day.py do backend).   |
//|                                                                  |
//| CostsTodayJson() é o par disto: comissão/swap/taxa que a         |
//| corretora lança como deal PRÓPRIO, sem símbolo nem posição.      |
//| Eram descartados aqui (o filtro de símbolo + BUY/SELL) e o total |
//| do dia saía subestimado — ver docs/ECOSSISTEMA.md §4.5.          |
//+------------------------------------------------------------------+
string ClosedTodayJson()
{
   MqlDateTime st;
   TimeToStruct(TimeCurrent(), st);
   st.hour = 0; st.min = 0; st.sec = 0;
   datetime start = StructToTime(st);
   if(!HistorySelect(start, TimeCurrent() + 300)) return "";

   string body = "";
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
   {
      ulong t = HistoryDealGetTicket(i);
      if(t == 0) continue;
      string sym = HistoryDealGetString(t, DEAL_SYMBOL);
      if(sym == "") continue;                       // depósitos/balanço
      long entry = HistoryDealGetInteger(t, DEAL_ENTRY);
      if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_INOUT && entry != DEAL_ENTRY_OUT_BY)
         continue;
      long dtype = HistoryDealGetInteger(t, DEAL_TYPE);
      if(dtype != DEAL_TYPE_BUY && dtype != DEAL_TYPE_SELL) continue;
      double profit = DealMoney(t);
      if(body != "") body += ",";
      body += "{\"ticket\":" + IntegerToString((long)t) +
              ",\"symbol\":\"" + SE_JsonEsc(sym) + "\"" +
              ",\"type\":\"" + (dtype == DEAL_TYPE_SELL ? "buy" : "sell") + "\"" +
              ",\"volume\":" + SE_Num(HistoryDealGetDouble(t, DEAL_VOLUME), 2) +
              ",\"profit\":" + SE_Num(profit, 2) +
              ",\"time\":" + IntegerToString(HistoryDealGetInteger(t, DEAL_TIME)) + "}";
   }
   return body;
}

//+------------------------------------------------------------------+
//| Custo de hoje que o ClosedToday NAO conta. Sao dois casos:       |
//|                                                                  |
//|  1. comissao/swap/taxa que a corretora lanca como deal PROPRIO,  |
//|     sem simbolo nem posicao (kind da corretora);                 |
//|  2. a comissao de ABERTURA de posicao que ainda esta aberta      |
//|     (kind "open") — ela sai do saldo na hora de abrir, mas o     |
//|     ClosedToday so olha deal de saida e nunca a veria.           |
//|                                                                  |
//| Nao e trade, entao vai em lista propria em vez de virar linha    |
//| falsa nos fechados. Deposito/saque ficam de fora: mexem no saldo |
//| sem ser resultado.                                               |
//+------------------------------------------------------------------+
string CostsTodayJson()
{
   MqlDateTime st;
   TimeToStruct(TimeCurrent(), st);
   st.hour = 0; st.min = 0; st.sec = 0;
   datetime start = StructToTime(st);
   if(!HistorySelect(start, TimeCurrent() + 300)) return "";

   string body = "";
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
   {
      ulong t = HistoryDealGetTicket(i);
      if(t == 0) continue;
      long dtype = HistoryDealGetInteger(t, DEAL_TYPE);
      long entry = HistoryDealGetInteger(t, DEAL_ENTRY);
      bool trade   = (dtype == DEAL_TYPE_BUY || dtype == DEAL_TYPE_SELL);
      bool fechando = (entry == DEAL_ENTRY_OUT || entry == DEAL_ENTRY_INOUT ||
                       entry == DEAL_ENTRY_OUT_BY);
      if(trade && fechando) continue;                 // já saiu no ClosedToday
      string kind = DealKind(dtype);
      if(kind == "balance" || kind == "credit" || kind == "bonus") continue;
      double money = DealMoney(t);
      if(money == 0.0) continue;
      if(trade) kind = "open";                        // comissão de abertura
      if(body != "") body += ",";
      body += "{\"ticket\":" + IntegerToString((long)t) +
              ",\"kind\":\"" + kind + "\"" +
              ",\"symbol\":\"" + SE_JsonEsc(HistoryDealGetString(t, DEAL_SYMBOL)) + "\"" +
              ",\"amount\":" + SE_Num(money, 2) +
              ",\"time\":" + IntegerToString(HistoryDealGetInteger(t, DEAL_TIME)) + "}";
   }
   return body;
}

//+------------------------------------------------------------------+
//| history_state.json — TODO deal do periodo, cru e separado.       |
//|                                                                  |
//| Arquivo proprio (e nao dentro do account_state) de proposito: o  |
//| account_state e reescrito a cada 1s e lido a cada 300ms, e o     |
//| historico so muda quando um trade fecha.                         |
//|                                                                  |
//| Manda entrada E saida com position_id: sem o deal de entrada nao |
//| existe duracao de trade — nem a comissao de abertura, que muita  |
//| corretora cobra nas duas pontas. profit/commission/swap/fee vao  |
//| CRUS: quem soma e o backend, que precisa mostrar custo separado. |
//+------------------------------------------------------------------+
string HistoryJson(const int total, const int from_idx)
{
   string body = "";
   for(int i = from_idx; i < total; i++)
   {
      ulong t = HistoryDealGetTicket(i);
      if(t == 0) continue;
      long dtype = HistoryDealGetInteger(t, DEAL_TYPE);
      long entry = HistoryDealGetInteger(t, DEAL_ENTRY);
      if(body != "") StringAdd(body, ",");
      // StringAdd e nao "+=": com 20 mil deals o += recopia a string inteira
      // a cada volta e o servico trava por segundos.
      StringAdd(body,
         "{\"ticket\":" + IntegerToString((long)t) +
         ",\"position\":" + IntegerToString(HistoryDealGetInteger(t, DEAL_POSITION_ID)) +
         ",\"symbol\":\"" + SE_JsonEsc(HistoryDealGetString(t, DEAL_SYMBOL)) + "\"" +
         ",\"kind\":\"" + DealKind(dtype) + "\"" +
         ",\"entry\":\"" + DealEntry(entry) + "\"" +
         ",\"volume\":" + SE_Num(HistoryDealGetDouble(t, DEAL_VOLUME), 2) +
         ",\"price\":" + SE_Num(HistoryDealGetDouble(t, DEAL_PRICE), 5) +
         ",\"profit\":" + SE_Num(HistoryDealGetDouble(t, DEAL_PROFIT), 2) +
         ",\"commission\":" + SE_Num(HistoryDealGetDouble(t, DEAL_COMMISSION), 2) +
         ",\"swap\":" + SE_Num(HistoryDealGetDouble(t, DEAL_SWAP), 2) +
         ",\"fee\":" + SE_Num(HistoryDealGetDouble(t, DEAL_FEE), 2) +
         ",\"time\":" + IntegerToString(HistoryDealGetInteger(t, DEAL_TIME)) + "}");
   }
   return body;
}

//+------------------------------------------------------------------+
//| Conferencia + escrita do historico. So regrava quando a historia |
//| mudou (dirty check por total + ultimo ticket).                   |
//+------------------------------------------------------------------+
void ExportHistory(const bool force)
{
   datetime start = 0;                       // 0 = tudo que o terminal tem
   bool complete = (InpHistoryDays <= 0);
   if(!complete) start = (datetime)((long)TimeCurrent() - (long)InpHistoryDays * 86400);
   if(!HistorySelect(start, TimeCurrent() + 300)) return;

   int total = HistoryDealsTotal();
   ulong lastTicket = (total > 0) ? HistoryDealGetTicket(total - 1) : 0;
   if(!force && total == gHistTotal && lastTicket == gHistLast) return;

   // teto de seguranca: leva os mais RECENTES e avisa que cortou (sem isso,
   // conta antiga demais faria o servico montar uma string gigante)
   int from_idx = 0;
   if(InpHistoryMaxDeals > 0 && total > InpHistoryMaxDeals)
   {
      from_idx = total - InpHistoryMaxDeals;
      complete = false;
   }

   string j = "{" + SE_Head() +
      ",\"days\":" + IntegerToString(InpHistoryDays) +
      ",\"from\":" + IntegerToString((long)start) +
      ",\"deals_total\":" + IntegerToString(total) +
      // complete = da pra conferir a soma dos deals contra o saldo da conta.
      // Cortado por dias ou pelo teto, a conferencia perde sentido e o
      // backend nao acusa diferenca que nao existe.
      ",\"complete\":" + (complete ? "true" : "false") +
      ",\"deals\":[" + HistoryJson(total, from_idx) + "]}";

   if(SE_WriteJson("history_state.json", j))
   {
      gHistTotal = total;
      gHistLast  = lastTicket;
      PrintFormat("AccountExport: historico exportado (%d deals%s).",
                  total - from_idx, complete ? ", completo" : ", cortado");
   }
}

//+------------------------------------------------------------------+
void ExportAccount()
{
   bool conn = (bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   string j = "{" + SE_Head() +
      ",\"connected\":" + (conn ? "true" : "false") +
      ",\"account\":{" +
        "\"login\":" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) +
        ",\"server\":\"" + SE_JsonEsc(AccountInfoString(ACCOUNT_SERVER)) + "\"" +
        ",\"currency\":\"" + SE_JsonEsc(AccountInfoString(ACCOUNT_CURRENCY)) + "\"" +
        ",\"balance\":" + SE_Num(AccountInfoDouble(ACCOUNT_BALANCE), 2) +
        ",\"equity\":" + SE_Num(AccountInfoDouble(ACCOUNT_EQUITY), 2) +
        ",\"margin\":" + SE_Num(AccountInfoDouble(ACCOUNT_MARGIN), 2) +
        ",\"margin_free\":" + SE_Num(AccountInfoDouble(ACCOUNT_MARGIN_FREE), 2) +
        ",\"profit\":" + SE_Num(AccountInfoDouble(ACCOUNT_PROFIT), 2) +
        ",\"leverage\":" + IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE)) + "}" +
      ",\"positions\":[" + PositionsJson() + "]" +
      ",\"closed_today\":[" + ClosedTodayJson() + "]" +
      ",\"costs_today\":[" + CostsTodayJson() + "]}";
   SE_WriteJson("account_state.json", j);
}

//+------------------------------------------------------------------+
void OnStart()
{
   PrintFormat("AccountExport: iniciado (conta a cada %ds, historico a cada %ds%s).",
               InpPeriodSec, InpHistorySec,
               InpHistoryDays > 0 ? StringFormat(", %d dias", InpHistoryDays) : ", ilimitado");
   ExportHistory(true);                    // primeira passada: sempre escreve
   datetime nextHist = TimeCurrent() + (int)MathMax(5, InpHistorySec);
   while(!IsStopped())
   {
      ExportAccount();
      if(TimeCurrent() >= nextHist)
      {
         ExportHistory(false);             // dirty check: so escreve se mudou
         nextHist = TimeCurrent() + (int)MathMax(5, InpHistorySec);
      }
      Sleep(MathMax(1, InpPeriodSec) * 1000);
   }
}
