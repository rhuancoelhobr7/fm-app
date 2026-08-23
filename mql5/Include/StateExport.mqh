//+------------------------------------------------------------------+
//|  StateExport.mqh — export de estado p/ o app mobile (fase 1)       |
//|  Cada indicador escreve seu proprio JSON em MQL5/Files/app_state/ |
//|  Escrita atomica: grava .tmp e move por cima (FileMove).         |
//|  O backend Python le, funde e serve pro app. NENHUM calculo aqui.|
//+------------------------------------------------------------------+
#ifndef __STATE_EXPORT_MQH__
#define __STATE_EXPORT_MQH__

#define SE_STATE_DIR "app_state\\"

//--- escapa string p/ JSON (aspas, barra, controle)
string SE_JsonEsc(const string s)
{
   string r = "";
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
   {
      ushort c = StringGetCharacter(s, i);
      if(c == '"')       r += "\\\"";
      else if(c == '\\') r += "\\\\";
      else if(c == '\n') r += "\\n";
      else if(c == '\r') r += "\\r";
      else if(c == '\t') r += "\\t";
      else if(c < 32)    r += " ";
      else               r += ShortToString(c);
   }
   return r;
}

//--- numero JSON seguro (NaN/inf viram 0)
string SE_Num(double v, int digits = 4)
{
   if(!MathIsValidNumber(v)) v = 0.0;
   return DoubleToString(v, digits);
}

//--- nome curto do timeframe (H1, H4, D1, W1, MN1...)
string SE_TfName(ENUM_TIMEFRAMES tf)
{
   if(tf == PERIOD_CURRENT) tf = (ENUM_TIMEFRAMES)_Period;
   string s = EnumToString(tf);            // "PERIOD_H1"
   StringReplace(s, "PERIOD_", "");
   if(s == "MN1") return "MN";
   return s;
}

//--- grava JSON de forma atomica em MQL5/Files/app_state/<name>
bool SE_WriteJson(const string name, const string json)
{
   string tmp = SE_STATE_DIR + name + ".tmp";
   string dst = SE_STATE_DIR + name;

   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE)
   {
      PrintFormat("StateExport: falha ao abrir %s (err=%d)", tmp, GetLastError());
      return false;
   }
   FileWriteString(h, json);
   FileClose(h);

   if(!FileMove(tmp, 0, dst, FILE_REWRITE))
   {
      PrintFormat("StateExport: falha no FileMove %s -> %s (err=%d)", tmp, dst, GetLastError());
      FileDelete(tmp);
      return false;
   }
   return true;
}

//--- cabecalho comum: timestamp do servidor + local
//    ts_gmt existe para o backend saber EXATAMENTE quanto o relogio do
//    servidor esta a frente do UTC. Sem ele o app fatia o dia no calendario
//    do broker (UTC+2/+3) em vez do da mesa, e um dia valido some da conta
//    por ter sido partido em dois. O backend tem estimativa de reserva, mas
//    so este campo e exato.
//
//    ts_srv (TimeTradeServer) existe porque o ts (TimeCurrent) CONGELA: ele
//    e a hora do ULTIMO TICK, entao com o mercado fechado ele para enquanto
//    o resto do mundo anda. Quem calculava o fuso por "ts - ts_local" ou
//    "ts - ts_gmt" via o deslocamento crescer hora a hora no fim de semana
//    (domingo de manha ja eram ~40h de erro, e o grafico do CSS carimbava a
//    abertura do dia no horario errado). TimeTradeServer e a hora do servidor
//    CALCULADA a partir do relogio do PC — anda sempre, mercado aberto ou
//    fechado. O par que vale para descobrir o fuso e ts_srv x ts_gmt; o ts
//    continua sendo o relogio de negociacao (ultimo tick), que e o que os
//    dados de mercado usam.
string SE_Head()
{
   return "\"ts\":" + IntegerToString((long)TimeCurrent()) +
          ",\"ts_local\":" + IntegerToString((long)TimeLocal()) +
          ",\"ts_gmt\":" + IntegerToString((long)TimeGMT()) +
          ",\"ts_srv\":" + IntegerToString((long)TimeTradeServer());
}

#endif // __STATE_EXPORT_MQH__
