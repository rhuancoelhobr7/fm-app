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
#property description "Exporta conta/posicoes/fechados do dia para app_state/account_state.json"

#include <StateExport.mqh>

input int InpPeriodSec = 2;    // intervalo entre exports (segundos)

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
//| inclui comissão e swap (paridade com day.py do backend).         |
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
      double profit = HistoryDealGetDouble(t, DEAL_PROFIT) +
                      HistoryDealGetDouble(t, DEAL_COMMISSION) +
                      HistoryDealGetDouble(t, DEAL_SWAP);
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
      ",\"closed_today\":[" + ClosedTodayJson() + "]}";
   SE_WriteJson("account_state.json", j);
}

//+------------------------------------------------------------------+
void OnStart()
{
   PrintFormat("AccountExport: iniciado (export a cada %ds).", InpPeriodSec);
   while(!IsStopped())
   {
      ExportAccount();
      Sleep(MathMax(1, InpPeriodSec) * 1000);
   }
}
