//+------------------------------------------------------------------+
//|                                     CurrencySlopeStrength.mq5     |
//|   Forca de moeda por slope de TMA, estilo Anderson Bonoto.       |
//|   - Linhas (TF do grafico) + box +/-0.2                          |
//|   - Painel com 3 timeframes lado a lado (ranking forte->fraca)   |
//|   - Sinal: moeda fora da box (|val|>box) = impulso.              |
//|     Topo fora por cima + fundo fora por baixo = trend novo.      |
//|   v2.34 - botao REPLAY: retrocede o ESTADO das linhas/painel a um |
//|     instante passado e o reconstroi FIELMENTE (ancora no tempo    |
//|     ABSOLUTO daquele bar, nao no bar 0). Assim a TMA nao "settla" |
//|     com barras futuras e o ATR e medido naquele instante — a tela |
//|     fica igual ao que era ao vivo. Botoes << < LIVE > >> + VLINE. |
//|     NENHUM calculo alterado; muda so a ANCORA temporal e o        |
//|     deslocamento do plot. Ao vivo o comportamento e identico.     |
//|   v2.33 - aba MATRIZ 8x8 por par (ideia do CSSM v1.40) +          |
//|   polimento visual. NENHUM calculo alterado:                     |
//|     * MATRIZ (botao MTX): celula (a,b) = valor de slope TMA do   |
//|       PAR a/b — a MESMA formula das linhas/painel (z do slope    |
//|       normalizado por ATR, clamp em ScaleMax), calculada no par  |
//|       direto, SEM agregar pela cesta. NAO e o t Newey-West do    |
//|       CSSM: aqui a matriz fala a lingua do proprio CSS.          |
//|       Barra FECHADA (kShift=1, sem repaint), TF das linhas.      |
//|       Verde/vermelho = par fora da box 0.20 (limiar ja validado  |
//|       no a19 Q5); cinza = dentro. Leitura descritiva, nao sinal. |
//|     * Rotulos na ponta das linhas (moeda + valor, anti-colisao)  |
//|       — usabilidade herdada do CSSM v1.10.                       |
//|     * Painel: titulo, celulas chapadas (borda = fundo, estilo    |
//|       CSSM), cabecalhos de coluna em cinza, aviso "leitura, nao  |
//|       sinal" no tom do CSSM. Objetos do painel no grupo CSS_p_   |
//|       p/ alternar painel <-> matriz sem vazamento de objetos.    |
//|   v2.32 - ciclo de fases (FORCA/EXAUSTAO/FRAQUEZA/EXPANSAO) e     |
//|   cascata MTF testados em a19/a20 (ta-research). Resultado:      |
//|     * ROTACAO existe como padrao (P=0.65-0.67 vs 0.33 acaso),    |
//|       MAS so 13-15% dos ciclos completam a volta; ~40% e falsa   |
//|       exaustao (volta p/ FORCA sem passar por FRAQUEZA).         |
//|     * Nivel 0.50 (exaustao "forte") NAO tem base empirica —      |
//|       transicao real ocorre perto de val~0.17 (borda da box).    |
//|     * Box 0.20 fixo E ADEQUADO (percentil ~46-52 em todos os TF, |
//|       estavel) — recalibragem por quantil por TF, REJEITADA.     |
//|     * Cascata MTF (MN/W1/D1/H4/H1 alinhados => grande movimento, |
//|       tese "Anderson/cascata") e NULA: lift 1.04-1.11 contra     |
//|       baseline embaralhado 1.07-1.08, sem monotonia, sem         |
//|       sobrevivencia out-of-sample. NAO usar alinhamento de TFs   |
//|       como gatilho de entrada.                                   |
//|     * Assinatura por moeda: JPY mostra continuacao pos-exaustao  |
//|       no D1; EUR/CHF/USD mostram reversao. Provavel regime da    |
//|       decada, NAO generalizar como regra.                        |
//|     * DECISAO: nenhuma mudanca no calculo ou nos limiares.       |
//|       Ciclo de fases permanece VOCABULARIO de leitura no painel, |
//|       nunca sinal de entrada (mesmo status do a13/v2.30).        |
//|     * PAINEL redesenhado conforme os achados:                    |
//|       - grid ranqueado com celulas coloridas (verde=forca,       |
//|         vermelho=fraqueza, cinza=box) + barra proporcional;      |
//|       - setas de direcao (k=3 barras FECHADAS, sem repaint);     |
//|         cor+seta = fase do ciclo a19 (verde+baixo=exaustao...);  |
//|       - horizonte REAL da TMA no header da coluna (H1*20h etc,   |
//|         licao WM_HOURS);                                         |
//|       - simbolos de peso + - ! ~ REMOVIDOS (a13/a13b nulos);     |
//|       - linhas pontilhadas 0.50 DESLIGADAS por padrao            |
//|         (InpShowExt religa; a19 Q1b);                            |
//|       - legenda cita a19/a20 e o status "leitura, nao sinal".    |
//|                                                                  |
//|   v2.31 - Phase 1: breadth por moeda x TF, marcadores */°,       |
//|   horizontes reais (ex. H1*20h), alertas com breadth.            |
//|   v2.30 - camada de "peso" (LEITURA, NAO SINAL):                 |
//|     * simbolo por moeda x TF no painel: + (dpeso>0, enchendo)    |
//|       - (dpeso<0, esvaziando), ! (conv: fora da box E            |
//|       esvaziando), ~ (retomada: dentro da box re-expandindo a    |
//|       favor). k = 3 barras FECHADAS do TF (pre-registro a13).    |
//|     * buffers 10..17 = dpeso por moeda (ordem USD,EUR,GBP,JPY,   |
//|       CHF,CAD,AUD,NZD) no TF das linhas, INDICATOR_CALCULATIONS  |
//|       p/ iCustom — LER COM shift>=1 (barra 0 em formacao).       |
//|     * camada de peso calculada SO em barra fechada (sem repaint).|
//|                                                                  |
//|   DISCLAIMER (leia antes de operar com isto): a camada de peso   |
//|   e VOCABULARIO de leitura — espelha os termos do especialista   |
//|   ("peso", "combustivel no fim", "retomada") para descrever o    |
//|   grafico. NAO tem valor preditivo demonstrado: o a13 (lente     |
//|   classic) e o a13b (ESTA lente, a da tela) testaram estas       |
//|   leituras em T0 contra o alvo Tokyo->NY e o resultado foi NULO  |
//|   nas duas lentes (ta-research, CHANGELOG 2026-07-06). Use como  |
//|   descricao do presente, nunca como previsao do dia.             |
//|   OBS: o slope "anti-lag" original e proprietario; aqui e padrao.|
//+------------------------------------------------------------------+
#property copyright "Estudo - Camada 2 (forca de moeda)"
#property version   "2.34"
#property description "+ botao REPLAY (retrocede o estado das linhas/painel fielmente) + MATRIZ 8x8 + rotulos de ponta"
#property indicator_separate_window
#property indicator_buffers 18
#property indicator_plots   9

#property indicator_type1   DRAW_LINE
#property indicator_label1  "USD"
#property indicator_color1  clrLime
#property indicator_type2   DRAW_LINE
#property indicator_label2  "EUR"
#property indicator_color2  clrDodgerBlue
#property indicator_type3   DRAW_LINE
#property indicator_label3  "GBP"
#property indicator_color3  clrRed
#property indicator_type4   DRAW_LINE
#property indicator_label4  "JPY"
#property indicator_color4  clrMagenta
#property indicator_type5   DRAW_LINE
#property indicator_label5  "CHF"
#property indicator_color5  clrSilver
#property indicator_type6   DRAW_LINE
#property indicator_label6  "CAD"
#property indicator_color6  clrOrange
#property indicator_type7   DRAW_LINE
#property indicator_label7  "AUD"
#property indicator_color7  clrGold
#property indicator_type8   DRAW_LINE
#property indicator_label8  "NZD"
#property indicator_color8  clrAqua
#property indicator_type9   DRAW_COLOR_LINE
#property indicator_label9  "PAR"
#property indicator_color9  clrLime,clrGreen,clrRed,clrFireBrick,clrTeal,clrHotPink
#property indicator_width9  2

#include <StateExport.mqh>

input int    InpMAPeriod = 20;   // periodo da TMA (original: 20)
input int    InpSlope    = 1;    // lookback do slope (original CSS: 1)
input int    InpVolWin   = 20;   // janela p/ normalizar pela volatilidade (legado)
input int    InpATRPeriod= 100;  // ATR p/ normalizar slope (original: 100)
input bool   InpUseATR   = true; // usar ATR(100) em vez de stdev (modo original)
input double InpScale    = 0.40; // escala (afine ate bater a faixa do Anderson)
input double InpBox      = 0.20; // box +/- (LevelCrossValue)
input double InpScaleMax = 1.00; // escala fixa da janela (+/-): enquadra a box
input int    InpBars     = 300;  // barras a plotar
input ENUM_TIMEFRAMES InpLineTF = PERIOD_CURRENT; // TF das LINHAS
input bool InpSyncBars = true; // sincronizar linhas com a barra do grafico (backtest)
input ENUM_TIMEFRAMES InpTF1 = PERIOD_H1;  // painel coluna 1
input ENUM_TIMEFRAMES InpTF2 = PERIOD_H4;  // painel coluna 2
input ENUM_TIMEFRAMES InpTF3 = PERIOD_D1;  // painel coluna 3
input ENUM_TIMEFRAMES InpTF4 = PERIOD_W1;  // painel coluna 4
input ENUM_TIMEFRAMES InpTF5 = PERIOD_MN1; // painel coluna 5
input int    InpWidth    = 2;    // espessura das linhas
input bool   InpPanel    = true; // mostrar painel
input double InpExtLevel = 0.50; // nivel exaustao (a19: SEM base empirica; ver InpShowExt)
input bool   InpShowExt  = false;// mostrar linhas 0.50? (a19 Q1b: transicao real ~0.17, nao 0.50)
input double InpTrigger  = 0.20; // trigger p/ cores de estado (modo par)
input int    InpPanelX   = 12;   // painel: margem a partir da DIREITA
input int    InpPanelY   = 16;   // painel Y
input int    InpFont     = 9;    // fonte do painel
input bool   InpMatrix   = true; // aba MATRIZ 8x8 por par (botao MTX) — v2.33
input bool   InpEndLabels= true; // rotulos na ponta das linhas (estilo CSSM) — v2.33
input bool   InpAlerts   = false; // alertas de cruzamento da box (ligue se quiser)
input double InpDiffThr  = 0.0;  // distancia minima de forca (regra de ouro)
input bool   InpAddSunday= true; // somar candle de domingo na segunda
input int    InpPesoK    = 3;    // k (barras fechadas do TF) p/ dpeso — pre-registro a13
input bool   InpReplay    = true; // botao REPLAY (retroceder estado das linhas) — v2.34
input int    InpReplayStep= 12;   // passo do replay << >> (em barras do grafico)

double B0[],B1[],B2[],B3[],B4[],B5[],B6[],B7[];
double Bpar[];  // buffer do plot 9 (linha do par, modo single)
double ColPar[];// buffer de cor do plot 9
// v2.30: dpeso por moeda no TF das linhas (buffers 10..17, CALCULATIONS).
// dpeso[t] = |val[t]| - |val[t-k]| em barras FECHADAS. Ler com shift>=1.
double D0[],D1s[],D2[],D3[],D4[],D5[],D6[],D7[];

string cur[8]   = {"USD","EUR","GBP","JPY","CHF","CAD","AUD","NZD"};
color  colArr[8]= {clrLime,clrDodgerBlue,clrRed,clrMagenta,clrSilver,clrOrange,clrGold,clrAqua};

string gPair[];
int    gBaseIdx[], gQuoteIdx[];
int    gPairsN = 0;
int    cnt[8];
bool   gReady = false;
string PFX = "CSS_";
// v2.33: grupos de objetos alternaveis (mesma infra do CSSM v1.40).
// Ambos comecam com PFX, entao o ObjectsDeleteAll(0,PFX) do OnDeinit
// continua limpando tudo.
string PPFX= "CSS_p_";  // objetos do painel-normal
string MPFX= "CSS_mx_"; // objetos da aba MATRIZ
bool   gMtx = false;    // aba MATRIZ ativa (persiste como o gSingle)
bool   gSingle = false; // estado do botao linha unica
bool   gBoxPrev[8];     // estado anterior: estava fora da box?
bool   gHide[8];        // moeda oculta? (toggle pelo painel)
int    gRowCur[8];      // linha r do painel (col A) -> indice da moeda
bool   gAlertInit=false;
// v2.34: REPLAY — congela o estado das linhas/painel num instante passado.
// gReplayTime=0 => ao vivo. Quando >0, TUDO e recalculado ancorado nesse
// tempo ABSOLUTO (nao no bar 0), reproduzindo fielmente a tela daquele
// momento: TMA "one-sided" na borda, ATR relativo aquele bar, sem futuro.
datetime gReplayTime=0;  // instante do replay (0 = ao vivo)
// SE_: no export AO VIVO cada TF usa a própria barra atual (ignora o
// InpSyncBars, que ancora no gráfico e é só p/ backtest). Não afeta o
// painel — só vale durante SE_ExportCSS. (Ponto 3: sem depender do TF do gráfico.)
bool gExportLive=false;
int      gReplayBars=0;  // deslocamento em barras do grafico (derivado, p/ plot)

//+------------------------------------------------------------------+
int CurIdx(string code){ for(int i=0;i<8;i++) if(cur[i]==code) return i; return -1; }
ENUM_TIMEFRAMES Rtf(ENUM_TIMEFRAMES tf){ return (tf==PERIOD_CURRENT)?(ENUM_TIMEFRAMES)_Period:tf; }
string TfStr(ENUM_TIMEFRAMES tf){ string s=EnumToString(Rtf(tf)); StringReplace(s,"PERIOD_",""); return s; }
double Clamp(double v,double lo,double hi){ return (v<lo?lo:(v>hi?hi:v)); }

//+------------------------------------------------------------------+
//| v2.34: tempo-ancora para os CopyClose. Ao vivo = tempo do bar 0  |
//| do grafico; em replay = gReplayTime (instante congelado). Todo o |
//| calculo passa a enxergar "agora" = essa ancora, entao a leitura  |
//| retrospectiva fica FIEL: a TMA nao "settla" com barras futuras e |
//| o ATR e medido em relacao aquele instante (nada do futuro entra).|
datetime AnchorTime()
{
   if(gReplayTime>0) return gReplayTime;
   datetime tt[];
   if(CopyTime(_Symbol,_Period,0,1,tt)==1) return tt[0];
   return 0;
}
//+------------------------------------------------------------------+
//| Desvio-padrao dos retornos (cl em serie: cl[0]=atual)            |
double Vol(const double &cl[], int n)
{
   int m=0; double s=0,s2=0;
   for(int i=0;i<n;i++){ if(cl[i+1]==0) continue; double r=(cl[i]-cl[i+1])/cl[i+1]; s+=r; s2+=r*r; m++; }
   if(m<2) return 0;
   double mean=s/m, var=s2/m-mean*mean;
   return (var>0)?MathSqrt(var):0;
}
//+------------------------------------------------------------------+
//| ATR em pontos do par, normalizado pelo proprio preco (cl serie). |
//| Retorna ATR relativo (ATR/preco) para escala comparavel.         |
double ATRrel(const double &cl[], int copied, int per)
{
   // Formula original CSS: ATR(100) deslocando +10 candles, dividido por 10.
   // addSundayToMonday: corretoras com candle de domingo deslocam +1.
   int shift=10 + (InpAddSunday?1:0);
   int n=MathMin(per,copied-1-shift);
   if(n<2) return 0;
   double s=0; int m=0;
   for(int i=shift;i<shift+n;i++)
   {
      if(i+1>=copied) break;
      double tr=MathAbs(cl[i]-cl[i+1]);
      s+=tr; m++;
   }
   if(m<1) return 0;
   double atr=(s/m)/10.0;            // divisao por 10 (original)
   double price=cl[0]; if(price==0) return 0;
   return atr/price;                 // relativo ao preco
}
//+------------------------------------------------------------------+
//| calcTma — replica EXATA da TMA do CSS original (Paul Gernard).   |
//| Original (shift = posicao do candle):                            |
//|   sum  = close[shift]*21;  sumw = 21;                            |
//|   for(jnx=1,knx=20; jnx<=20; jnx++,knx--){                       |
//|     sum  += close[shift+jnx]*knx; sumw += knx;                   |
//|     if(jnx<=shift){ sum += close[shift-jnx]*knx; sumw += knx; }  |
//|   }                                                              |
//|   return sum/sumw;                                               |
//| cl em serie (cl[0]=atual). i faz o papel de "shift".            |
//| Param N mantido por compatibilidade; a janela fixa e 20 (peso21).|
void TMA(const double &cl[], int copied, int N, double &out[])
{
   ArrayResize(out,copied); ArraySetAsSeries(out,true);
   for(int i=0;i<copied;i++)   // i = shift (posicao do candle)
   {
      double dblSum  = cl[i]*21.0;
      double dblSumw = 21.0;
      for(int jnx=1, knx=20; jnx<=20; jnx++, knx--)
      {
         int back = i+jnx;              // close[shift+jnx] (mais antigo)
         if(back < copied){ dblSum += cl[back]*knx; dblSumw += knx; }
         if(jnx <= i)                   // close[shift-jnx] (mais recente)
         {
            int fwd = i-jnx;
            if(fwd >= 0){ dblSum += cl[fwd]*knx; dblSumw += knx; }
         }
      }
      out[i] = (dblSumw>0)? dblSum/dblSumw : cl[i];
   }
}
//+------------------------------------------------------------------+
//| Valor de forca por moeda na barra de shift k p/ um TF.           |
//| k=0: barra em formacao (painel legado). k>=1: barra FECHADA —    |
//| e o que a camada de peso do v2.30 usa (sem repaint).             |
int ComputeAt(ENUM_TIMEFRAMES tf, int kShift, double &out[])
{
   double acc[8]; ArrayInitialize(acc,0);
   int good=0;
   int W = 2*InpMAPeriod + InpSlope + MathMax(InpVolWin,InpATRPeriod) + 16;
   double rs = MathSqrt((double)InpSlope);

   // Ancora temporal p/ backtest e REPLAY (v2.34): alinha o calculo com
   // a barra 0 do grafico (ao vivo) ou com o instante congelado do replay.
   datetime anchor=AnchorTime();
   bool useAnchor=((InpSyncBars && !gExportLive) || gReplayTime>0) && anchor>0;

   for(int p=0;p<gPairsN;p++)
   {
      double cl[]; ArraySetAsSeries(cl,true);
      int copied;
      if(useAnchor) copied=CopyClose(gPair[p],tf,anchor,W,cl);
      else          copied=CopyClose(gPair[p],tf,0,W,cl);
      if(copied < InpMAPeriod+InpSlope+kShift+3) continue;
      double norm;
      if(InpUseATR) norm=ATRrel(cl,copied,InpATRPeriod)*rs;
      else          norm=Vol(cl, MathMin(InpVolWin,copied-1))*rs;
      double tma[]; TMA(cl,copied,InpMAPeriod,tma);
      if(kShift+InpSlope>copied-1) continue;
      double prev=tma[kShift+InpSlope]; if(prev==0) continue;
      double price=cl[kShift]; if(price==0) continue;
      double z=((tma[kShift]-prev)/price)/(norm+1e-12);
      acc[gBaseIdx[p]]  += Clamp(z*InpScale,-(InpScaleMax-0.02),(InpScaleMax-0.02));
      acc[gQuoteIdx[p]] -= Clamp(z*InpScale,-(InpScaleMax-0.02),(InpScaleMax-0.02));
      good++;
   }
   for(int c=0;c<8;c++) out[c]=(cnt[c]>0)?acc[c]/cnt[c]:0;
   return good;
}
int ComputeNow(ENUM_TIMEFRAMES tf, double &out[]) { return ComputeAt(tf,0,out); }
//+------------------------------------------------------------------+
//| v2.33: valor de slope POR PAR p/ a aba MATRIZ.                   |
//| Replica passo a passo o corpo por-par do ComputeAt (mesmo W,     |
//| mesma ancora, mesmo norm/TMA/z/clamp) — so NAO agrega na cesta.  |
//| pv[p] = valor do par gPair[p] orientado base->quote.             |
//| ComputeAt fica intocado (contrato v2.32 preservado).             |
int ComputePairVals(ENUM_TIMEFRAMES tf, int kShift, double &pv[], bool &pok[])
{
   ArrayResize(pv,gPairsN); ArrayResize(pok,gPairsN);
   int good=0;
   int W = 2*InpMAPeriod + InpSlope + MathMax(InpVolWin,InpATRPeriod) + 16;
   double rs = MathSqrt((double)InpSlope);

   datetime anchor=AnchorTime();                 // v2.34: ao vivo ou replay
   bool useAnchor=((InpSyncBars && !gExportLive) || gReplayTime>0) && anchor>0;

   for(int p=0;p<gPairsN;p++)
   {
      pv[p]=0.0; pok[p]=false;
      double cl[]; ArraySetAsSeries(cl,true);
      int copied;
      if(useAnchor) copied=CopyClose(gPair[p],tf,anchor,W,cl);
      else          copied=CopyClose(gPair[p],tf,0,W,cl);
      if(copied < InpMAPeriod+InpSlope+kShift+3) continue;
      double norm;
      if(InpUseATR) norm=ATRrel(cl,copied,InpATRPeriod)*rs;
      else          norm=Vol(cl, MathMin(InpVolWin,copied-1))*rs;
      double tma[]; TMA(cl,copied,InpMAPeriod,tma);
      if(kShift+InpSlope>copied-1) continue;
      double prev=tma[kShift+InpSlope]; if(prev==0) continue;
      double price=cl[kShift]; if(price==0) continue;
      double z=((tma[kShift]-prev)/price)/(norm+1e-12);
      pv[p]=Clamp(z*InpScale,-(InpScaleMax-0.02),(InpScaleMax-0.02));
      pok[p]=true; good++;
   }
   return good;
}
//+------------------------------------------------------------------+
//| v2.32: setas de direcao por moeda p/ um TF (barras FECHADAS).    |
//| dir[c] = +1 subindo, -1 caindo, 0 lateral (delta em k barras).   |
//| Junto com a cor da celula (posicao vs box) isso forma a leitura  |
//| do CICLO a19: verde+cima=FORCA, verde+baixo=EXAUSTAO,            |
//| cinza/verm+baixo=FRAQUEZA, cinza+cima=EXPANSAO. Descricao, nao   |
//| sinal: so 13-15% dos ciclos completam; ~40% e falsa exaustao.    |
//| Substitui os simbolos de peso + - ! ~ (a13/a13b: NULOS).         |
bool PhaseDir(ENUM_TIMEFRAMES tf, int &dir[])
{
   double Vn[8], Vp[8];
   int g1=ComputeAt(tf,1,Vn);                 // ultima barra fechada
   int g2=ComputeAt(tf,1+InpPesoK,Vp);        // k barras fechadas atras
   if(g1<1 || g2<1){ for(int c=0;c<8;c++) dir[c]=0; return false; }
   for(int c=0;c<8;c++)
   {
      double d=Vn[c]-Vp[c];
      dir[c]=(d>0)?1:((d<0)?-1:0);
   }
   return true;
}
//+------------------------------------------------------------------+
// Detecta moedas do par atual para modo linha unica
void GetPairCurrencies(int &iBase, int &iQuote)
{
   iBase  = CurIdx(SymbolInfoString(_Symbol, SYMBOL_CURRENCY_BASE));
   iQuote = CurIdx(SymbolInfoString(_Symbol, SYMBOL_CURRENCY_PROFIT));
}

// Determina indice de cor (0-5) pelo estado do slope (estilo CSS original):
// 0=Up acelerando, 1=Up desacelerando(exaustao), 2=Dn acelerando,
// 3=Dn desacelerando(exaustao), 4=Mid subindo, 5=Mid descendo.
int ColorState(double v, double vPrev)
{
   double trg=InpTrigger;
   // paleta plot9: 0=Lime(alta acel) 1=Green(alta desacel/exaustao)
   // 2=Red(baixa acel) 3=FireBrick(baixa desacel) 4=Teal(box sobe) 5=HotPink(box desce)
   if(v > trg)        return (v < vPrev) ? 1 : 0;
   else if(v < -trg)  return (v < vPrev) ? 2 : 3;
   else               return (v < vPrev) ? 5 : 4;
}

void Fill(double &buf[],int c,int kbars,int total,const double &S[])
{
   // Limpa o buffer da moeda
   for(int idx=0;idx<total;idx++) buf[idx]=EMPTY_VALUE;

   // No modo single, as 8 linhas de moeda ficam ocultas
   if(gSingle) return;

   // Modo 8 linhas normal
   if(cnt[c]<=0) return;
   if(gHide[c]) return;
   // v2.34: desloca o plot por gReplayBars — o "agora" do replay cai na
   // barra do cursor e nada e desenhado a direita dela (sem futuro).
   for(int k=0;k<kbars;k++)
   {
      int idx=total-1-gReplayBars-k; if(idx<0) break;
      buf[idx]=S[c*kbars+k]/cnt[c];
   }
}

// Preenche o plot dedicado do PAR (modo single)
void FillPar(int kbars,int total,const double &S[])
{
   for(int idx=0;idx<total;idx++){ Bpar[idx]=EMPTY_VALUE; ColPar[idx]=0; }
   if(!gSingle) return;

   int iBase=-1, iQuote=-1;
   GetPairCurrencies(iBase,iQuote);
   if(iBase<0 || iQuote<0) return;          // par fora do G8 -> vazio
   if(cnt[iBase]<=0 || cnt[iQuote]<=0) return;

   double prevVal=0; bool first=true;
   for(int k=kbars-1;k>=0;k--)
   {
      int idx=total-1-gReplayBars-k; if(idx<0) continue;  // v2.34: offset replay
      double vb=S[iBase *kbars+k]/cnt[iBase];
      double vq=S[iQuote*kbars+k]/cnt[iQuote];
      double val=Clamp(vb-vq,-(InpScaleMax-0.02),(InpScaleMax-0.02));
      Bpar[idx]=val;
      ColPar[idx]=ColorState(val, first?val:prevVal);
      prevVal=val; first=false;
   }
}
// v2.30: preenche os buffers 10..17 com dpeso = |val_t| - |val_{t-k}|
// no TF das linhas. A barra 0 (em formacao) tambem recebe valor — por
// isso consumidores via iCustom DEVEM ler com shift>=1 (documentado).
void FillDpeso(int kbars,int total,const double &S[])
{
   for(int idx=0;idx<total;idx++)
   { D0[idx]=EMPTY_VALUE; D1s[idx]=EMPTY_VALUE; D2[idx]=EMPTY_VALUE;
     D3[idx]=EMPTY_VALUE; D4[idx]=EMPTY_VALUE; D5[idx]=EMPTY_VALUE;
     D6[idx]=EMPTY_VALUE; D7[idx]=EMPTY_VALUE; }
   for(int c=0;c<8;c++)
   {
      for(int k=0;k<kbars;k++)
      {
         int idx=total-1-gReplayBars-k; if(idx<0) break;  // v2.34: offset replay
         double v=EMPTY_VALUE;
         if(cnt[c]>0 && k+InpPesoK<kbars)
            v=MathAbs(S[c*kbars+k]/cnt[c])-MathAbs(S[c*kbars+k+InpPesoK]/cnt[c]);
         switch(c)
         {
            case 0: D0[idx]=v;  break; case 1: D1s[idx]=v; break;
            case 2: D2[idx]=v;  break; case 3: D3[idx]=v;  break;
            case 4: D4[idx]=v;  break; case 5: D5[idx]=v;  break;
            case 6: D6[idx]=v;  break; case 7: D7[idx]=v;  break;
         }
      }
   }
}
//+------------------------------------------------------------------+
bool ComputeSeries()
{
   int total=ArraySize(B0);
   if(total<InpMAPeriod+InpSlope+MathMax(InpVolWin,InpATRPeriod)+6 || gPairsN<1) return false;
   int kbars=MathMin(InpBars,total-2);
   double S[]; ArrayResize(S,8*kbars); ArrayInitialize(S,0);
   int W=kbars+2*InpMAPeriod+InpSlope+MathMax(InpVolWin,InpATRPeriod)+16;
   double rs=MathSqrt((double)InpSlope);
   int good=0;
   ENUM_TIMEFRAMES tf=Rtf(InpLineTF);

   // Ancora temporal: no backtest/historico (e no REPLAY v2.34) usa o tempo
   // da barra-ancora do grafico para alinhar as linhas com as barras antigas.
   // Em replay a ancora e o instante congelado (gReplayTime), reconstruindo
   // fielmente o que estava na tela naquele momento (sem barras futuras).
   datetime anchor=AnchorTime();
   bool useAnchor=((InpSyncBars && !gExportLive) || gReplayTime>0) && anchor>0;

   for(int p=0;p<gPairsN;p++)
   {
      double cl[]; ArraySetAsSeries(cl,true);
      int copied;
      if(useAnchor)
         copied=CopyClose(gPair[p],tf,anchor,W,cl);  // ancorado no tempo
      else
         copied=CopyClose(gPair[p],tf,0,W,cl);
      if(copied < InpMAPeriod+InpSlope+3) continue;
      good++;
      double norm;
      if(InpUseATR) norm=ATRrel(cl,copied,InpATRPeriod)*rs;
      else          norm=Vol(cl, MathMin(InpVolWin,copied-1))*rs;
      double tma[]; TMA(cl,copied,InpMAPeriod,tma);
      int bi=gBaseIdx[p], qi=gQuoteIdx[p];
      for(int k=0;k<kbars;k++)
      {
         if(k+InpSlope>copied-1) break;
         double prev=tma[k+InpSlope]; if(prev==0) continue;
         double price=cl[k]; if(price==0) continue;
         double z=((tma[k]-prev)/price)/(norm+1e-12);
         double val=Clamp(z*InpScale,-(InpScaleMax-0.02),(InpScaleMax-0.02));
         S[bi*kbars+k]+=val; S[qi*kbars+k]-=val;
      }
   }
   Fill(B0,0,kbars,total,S); Fill(B1,1,kbars,total,S);
   Fill(B2,2,kbars,total,S); Fill(B3,3,kbars,total,S);
   Fill(B4,4,kbars,total,S); Fill(B5,5,kbars,total,S);
   Fill(B6,6,kbars,total,S); Fill(B7,7,kbars,total,S);
   FillPar(kbars,total,S);
   FillDpeso(kbars,total,S);
   return (good>=MathMax(1,gPairsN/2));
}
//+------------------------------------------------------------------+
void Lbl(string nm,int win,int x,int y,string txt,color cl)
{
   if(ObjectFind(0,nm)<0) ObjectCreate(0,nm,OBJ_LABEL,win,0,0);
   ObjectSetInteger(0,nm,OBJPROP_XDISTANCE,x);
   ObjectSetInteger(0,nm,OBJPROP_YDISTANCE,y);
   ObjectSetInteger(0,nm,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,nm,OBJPROP_ANCHOR,ANCHOR_LEFT_UPPER);
   ObjectSetString (0,nm,OBJPROP_TEXT,txt);
   ObjectSetString (0,nm,OBJPROP_FONT,"Consolas");
   ObjectSetInteger(0,nm,OBJPROP_FONTSIZE,InpFont);
   ObjectSetInteger(0,nm,OBJPROP_COLOR,cl);
   ObjectSetInteger(0,nm,OBJPROP_BACK,false);
   ObjectSetInteger(0,nm,OBJPROP_SELECTABLE,false);
}
// v2.33: borda parametrizavel (default = comportamento v2.32). Celulas
// internas passam borda = fundo (visual chapado, estilo CSSM).
void Rect(string nm,int win,int x,int y,int w,int hgt,color bg,color border=C'80,80,90')
{
   if(ObjectFind(0,nm)<0) ObjectCreate(0,nm,OBJ_RECTANGLE_LABEL,win,0,0);
   ObjectSetInteger(0,nm,OBJPROP_XDISTANCE,x);
   ObjectSetInteger(0,nm,OBJPROP_YDISTANCE,y);
   ObjectSetInteger(0,nm,OBJPROP_XSIZE,w);
   ObjectSetInteger(0,nm,OBJPROP_YSIZE,hgt);
   ObjectSetInteger(0,nm,OBJPROP_BGCOLOR,bg);
   ObjectSetInteger(0,nm,OBJPROP_BORDER_TYPE,BORDER_FLAT);
   ObjectSetInteger(0,nm,OBJPROP_COLOR,border);
   ObjectSetInteger(0,nm,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,nm,OBJPROP_BACK,false);
   ObjectSetInteger(0,nm,OBJPROP_SELECTABLE,false);
}
//+------------------------------------------------------------------+
void HLine(string nm,int win,double price,color cl,int w)
{
   if(ObjectFind(0,nm)<0) ObjectCreate(0,nm,OBJ_HLINE,win,0,price);
   ObjectSetDouble (0,nm,OBJPROP_PRICE,price);
   ObjectSetInteger(0,nm,OBJPROP_COLOR,cl);
   ObjectSetInteger(0,nm,OBJPROP_WIDTH,w);
   ObjectSetInteger(0,nm,OBJPROP_STYLE,STYLE_SOLID);
   ObjectSetInteger(0,nm,OBJPROP_BACK,true);
   ObjectSetInteger(0,nm,OBJPROP_SELECTABLE,false);
}
// v2.34: cria/atualiza um botao generico (usado pela barra de REPLAY).
void MkBtn(string nm,int win,int x,int w,int y,string txt)
{
   if(ObjectFind(0,nm)<0)
   {
      ObjectCreate(0,nm,OBJ_BUTTON,win,0,0);
      ObjectSetInteger(0,nm,OBJPROP_CORNER,CORNER_LEFT_UPPER);
      ObjectSetString (0,nm,OBJPROP_FONT,"Consolas");
      ObjectSetInteger(0,nm,OBJPROP_FONTSIZE,8);
      ObjectSetInteger(0,nm,OBJPROP_COLOR,clrWhite);
      ObjectSetInteger(0,nm,OBJPROP_BGCOLOR,C'50,50,65');
      ObjectSetInteger(0,nm,OBJPROP_SELECTABLE,false);
   }
   ObjectSetInteger(0,nm,OBJPROP_XDISTANCE,x);
   ObjectSetInteger(0,nm,OBJPROP_YDISTANCE,y);
   ObjectSetInteger(0,nm,OBJPROP_XSIZE,w);
   ObjectSetInteger(0,nm,OBJPROP_YSIZE,18);
   ObjectSetString (0,nm,OBJPROP_TEXT,txt);
   ObjectSetInteger(0,nm,OBJPROP_STATE,false);
}
void DrawBtn(int win)
{
   string nm = PFX+"btnSingle";
   if(ObjectFind(0,nm)<0)
   {
      ObjectCreate(0,nm,OBJ_BUTTON,win,0,0);
      ObjectSetInteger(0,nm,OBJPROP_CORNER,   CORNER_LEFT_UPPER);
      ObjectSetInteger(0,nm,OBJPROP_XDISTANCE,6);
      ObjectSetInteger(0,nm,OBJPROP_YDISTANCE,4);
      ObjectSetInteger(0,nm,OBJPROP_XSIZE,    90);
      ObjectSetInteger(0,nm,OBJPROP_YSIZE,    18);
      ObjectSetString (0,nm,OBJPROP_FONT,     "Consolas");
      ObjectSetInteger(0,nm,OBJPROP_FONTSIZE, 8);
      ObjectSetInteger(0,nm,OBJPROP_SELECTABLE,false);
   }
   // Botao RESET (limpa moedas ocultas)
   string rn=PFX+"btnReset";
   if(ObjectFind(0,rn)<0)
   {
      ObjectCreate(0,rn,OBJ_BUTTON,win,0,0);
      ObjectSetInteger(0,rn,OBJPROP_CORNER,CORNER_LEFT_UPPER);
      ObjectSetInteger(0,rn,OBJPROP_XDISTANCE,150);
      ObjectSetInteger(0,rn,OBJPROP_YDISTANCE,4);
      ObjectSetInteger(0,rn,OBJPROP_XSIZE,70);
      ObjectSetInteger(0,rn,OBJPROP_YSIZE,18);
      ObjectSetString (0,rn,OBJPROP_FONT,"Consolas");
      ObjectSetInteger(0,rn,OBJPROP_FONTSIZE,8);
      ObjectSetInteger(0,rn,OBJPROP_COLOR,clrWhite);
      ObjectSetInteger(0,rn,OBJPROP_BGCOLOR,C'70,40,40');
      ObjectSetString (0,rn,OBJPROP_TEXT,"[ RESET ]");
      ObjectSetInteger(0,rn,OBJPROP_SELECTABLE,false);
   }

   // v2.33: botao MTX (aba matriz por par) — mesma infra do CSSM v1.40
   if(InpMatrix)
   {
      string nx=PFX+"btnMtx";
      if(ObjectFind(0,nx)<0)
      {
         ObjectCreate(0,nx,OBJ_BUTTON,win,0,0);
         ObjectSetInteger(0,nx,OBJPROP_CORNER,CORNER_LEFT_UPPER);
         ObjectSetInteger(0,nx,OBJPROP_XDISTANCE,228);
         ObjectSetInteger(0,nx,OBJPROP_YDISTANCE,4);
         ObjectSetInteger(0,nx,OBJPROP_XSIZE,52);
         ObjectSetInteger(0,nx,OBJPROP_YSIZE,18);
         ObjectSetString (0,nx,OBJPROP_FONT,"Consolas");
         ObjectSetInteger(0,nx,OBJPROP_FONTSIZE,8);
         ObjectSetInteger(0,nx,OBJPROP_SELECTABLE,false);
      }
      ObjectSetString (0,nx,OBJPROP_TEXT,"[ MTX ]");
      if(gMtx)
      {
         ObjectSetInteger(0,nx,OBJPROP_COLOR,clrBlack);
         ObjectSetInteger(0,nx,OBJPROP_BGCOLOR,clrGoldenrod);
      }
      else
      {
         ObjectSetInteger(0,nx,OBJPROP_COLOR,clrWhite);
         ObjectSetInteger(0,nx,OBJPROP_BGCOLOR,C'50,50,65');
         ObjectSetInteger(0,nx,OBJPROP_STATE,false);
      }
   }

   if(gSingle)
   {
      ObjectSetString (0,nm,OBJPROP_TEXT,   "[ PAR (1 LINHA) ]");
      ObjectSetInteger(0,nm,OBJPROP_COLOR,  clrBlack);
      ObjectSetInteger(0,nm,OBJPROP_BGCOLOR,clrLimeGreen);
   }
   else
   {
      ObjectSetString (0,nm,OBJPROP_TEXT,   "[ 8 LINHAS ]");
      ObjectSetInteger(0,nm,OBJPROP_COLOR,  clrWhite);
      ObjectSetInteger(0,nm,OBJPROP_BGCOLOR,C'50,50,65');
   }

   // v2.34: barra de REPLAY (2a linha) — retrocede/avanca o instante.
   if(InpReplay)
   {
      int ry=26;
      MkBtn(PFX+"rvBB",  win,  6,34,ry,"[<<]");
      MkBtn(PFX+"rvB",   win, 44,28,ry,"[<]");
      MkBtn(PFX+"rvLive",win, 76,52,ry,"[LIVE]");
      MkBtn(PFX+"rvF",   win,132,28,ry,"[>]");
      MkBtn(PFX+"rvFF",  win,164,34,ry,"[>>]");
      bool live=(gReplayTime<=0);
      ObjectSetInteger(0,PFX+"rvLive",OBJPROP_COLOR,  live?clrBlack:clrWhite);
      ObjectSetInteger(0,PFX+"rvLive",OBJPROP_BGCOLOR,live?clrLimeGreen:C'50,50,65');
      string st = live ? "AO VIVO"
                       : StringFormat("REPLAY %s  (-%d barras)",
                         TimeToString(gReplayTime,TIME_DATE|TIME_MINUTES), gReplayBars);
      Lbl(PFX+"rvLbl",win,204,ry+4, st, live?C'150,150,150':clrGold);
   }
}

void DrawBox(int win)
{
   HLine(PFX+"bxhi", win,  InpBox,     clrForestGreen, 2);
   HLine(PFX+"bxlo", win, -InpBox,     clrFireBrick,   2);
   HLine(PFX+"bxmid",win,  0.0,        C'70,70,80',    1);
   // Linhas de exaustao 0.50: DESLIGADAS por padrao (a19 Q1b — a
   // transicao exaustao->fraqueza real ocorre perto de ~0.17, nao 0.50)
   if(InpShowExt)
   {
      if(ObjectFind(0,PFX+"exhi")<0) ObjectCreate(0,PFX+"exhi",OBJ_HLINE,win,0, InpExtLevel);
      ObjectSetDouble (0,PFX+"exhi",OBJPROP_PRICE, InpExtLevel);
      ObjectSetInteger(0,PFX+"exhi",OBJPROP_COLOR, clrDimGray);
      ObjectSetInteger(0,PFX+"exhi",OBJPROP_STYLE, STYLE_DOT);
      ObjectSetInteger(0,PFX+"exhi",OBJPROP_WIDTH, 1);
      ObjectSetInteger(0,PFX+"exhi",OBJPROP_SELECTABLE,false);
      if(ObjectFind(0,PFX+"exlo")<0) ObjectCreate(0,PFX+"exlo",OBJ_HLINE,win,0,-InpExtLevel);
      ObjectSetDouble (0,PFX+"exlo",OBJPROP_PRICE,-InpExtLevel);
      ObjectSetInteger(0,PFX+"exlo",OBJPROP_COLOR, clrDimGray);
      ObjectSetInteger(0,PFX+"exlo",OBJPROP_STYLE, STYLE_DOT);
      ObjectSetInteger(0,PFX+"exlo",OBJPROP_WIDTH, 1);
      ObjectSetInteger(0,PFX+"exlo",OBJPROP_SELECTABLE,false);
   }
   else
   {
      if(ObjectFind(0,PFX+"exhi")>=0) ObjectDelete(0,PFX+"exhi");
      if(ObjectFind(0,PFX+"exlo")>=0) ObjectDelete(0,PFX+"exlo");
   }
}
//+------------------------------------------------------------------+
//+------------------------------------------------------------------+
//| v2.32: horizonte REAL da TMA(20) por TF (licao WM_HOURS v1.41).  |
//| 20 barras de H1 = 20h; de D1 = 20d — colunas nao sao comparaveis |
//| sem esse rotulo.                                                 |
string HorizonStr(ENUM_TIMEFRAMES tf)
{
   long sec=(long)PeriodSeconds(Rtf(tf))*InpMAPeriod;
   long h=sec/3600;
   if(h<72)        return StringFormat("%dh",(int)h);
   long d=h/24;
   if(d<90)        return StringFormat("%dd",(int)d);
   long m=(long)MathRound((double)d/30.0);
   return StringFormat("%dm",(int)m);
}
//+------------------------------------------------------------------+
void DrawCol(int win,int x,int y,int rh,int colW,ENUM_TIMEFRAMES tf,const double &V[],const int &dir[],string cid)
{
   int ord[8]; for(int i=0;i<8;i++) ord[i]=i;
   for(int i=0;i<7;i++) for(int j=i+1;j<8;j++)
      if(V[ord[j]]>V[ord[i]]){ int t=ord[i]; ord[i]=ord[j]; ord[j]=t; }
   double spread = V[ord[0]] - V[ord[7]]; // distancia forte-fraca
   bool trend = (V[ord[0]]>InpBox && V[ord[7]]<-InpBox);
   bool hasGas = (spread >= InpDiffThr);  // regra de ouro: precisa de distancia
   string mark = (trend && hasGas) ? " >>" : (trend ? " >" : "");
   // header com horizonte real da TMA (v2.31/WM_HOURS); cinza como os
   // cabecalhos de coluna do CSSM, ouro quando ha trend+distancia
   Lbl(PPFX+cid+"h",win,x,y, TfStr(tf)+ShortToString(0x00B7)+HorizonStr(tf)+mark,
       (trend&&hasGas)?clrGold:C'150,150,150');
   string up=ShortToString(0x25B2), dn=ShortToString(0x25BC); // seta cima/baixo
   for(int r=0;r<8;r++)
   {
      int c=ord[r];
      // celula colorida pela posicao vs box (box 0.20 VALIDADA no a19 Q5)
      color cellBg;
      if(V[c]>= InpBox)      cellBg=C'18,64,28';   // verde  = forca
      else if(V[c]<=-InpBox) cellBg=C'78,22,22';   // vermelho = fraqueza
      else                   cellBg=C'38,38,46';   // cinza  = dentro da box
      if(gHide[c])           cellBg=C'30,30,34';
      // celula chapada (borda = fundo, estilo CSSM)
      Rect(PPFX+cid+"cell"+(string)r,win,x-2,y+rh*(r+1)-1,colW-4,rh-1,cellBg,cellBg);
      // barra de forca proporcional (|V| / ScaleMax) na base da celula
      int wmax=colW-8;
      int wbar=(int)MathRound(wmax*MathMin(MathAbs(V[c])/InpScaleMax,1.0));
      color barc=(V[c]>=0)?C'70,190,90':C'220,90,80';
      if(gHide[c]) barc=C'70,70,70';
      Rect(PPFX+cid+"bar"+(string)r,win,x,y+rh*(r+1)+rh-4,MathMax(wbar,1),2,barc,barc);
      // seta de direcao (k=3 barras fechadas; leitura do ciclo a19)
      string ar=(dir[c]>0)?up:((dir[c]<0)?dn:ShortToString(0x00B7));
      color shown = gHide[c] ? C'90,90,90' : colArr[c];
      string vis  = gHide[c] ? " (off)" : "";
      string lblName=PPFX+cid+(string)r;
      Lbl(lblName,win,x,y+rh*(r+1),
          StringFormat("%-3s %+5.2f %s%s",cur[c],V[c],ar,vis), shown);
      if(cid=="a")
      {
         gRowCur[r]=c;  // mapeia linha -> moeda
         ObjectSetInteger(0,lblName,OBJPROP_SELECTABLE,true);  // permite clique
         ObjectSetInteger(0,lblName,OBJPROP_SELECTED,false);
      }

   }
}
void DrawPanel(const double &V1[],const double &V2[],const double &V3[],
               const double &V4[],const double &V5[])
{
   if(!InpPanel) return;
   int win=ChartWindowFind(); if(win<0) return;
   int rh=InpFont+9, colW=94, yTop=InpPanelY;
   int y=yTop+rh;                 // v2.33: linha de titulo acima das colunas
   int panelW=colW*5+12;
   int cw=(int)ChartGetInteger(0,CHART_WIDTH_IN_PIXELS);
   // Ancora pela direita. Se nao couber, fica preso na borda esquerda.
   int x=cw-InpPanelX-panelW+6; if(x<6) x=6;
   Rect(PPFX+"bg",win,x-6,yTop-6, panelW, rh*12+12, C'24,24,32');
   // titulo no estilo do cabecalho do CSSM
   Lbl(PPFX+"hd",win,x,yTop,
       StringFormat("CSS FORCA (TMA)  linhas:%s  box:%.2f",
                    TfStr(InpLineTF),InpBox), clrWhiteSmoke);
   // v2.32: setas de direcao por TF (barras fechadas, sem repaint)
   int d1[8],d2[8],d3[8],d4[8],d5[8];
   PhaseDir(Rtf(InpTF1),d1); PhaseDir(Rtf(InpTF2),d2);
   PhaseDir(Rtf(InpTF3),d3); PhaseDir(Rtf(InpTF4),d4);
   PhaseDir(Rtf(InpTF5),d5);
   DrawCol(win,x,            y,rh,colW,InpTF1,V1,d1,"a");
   DrawCol(win,x+colW,       y,rh,colW,InpTF2,V2,d2,"b");
   DrawCol(win,x+colW*2,     y,rh,colW,InpTF3,V3,d3,"c");
   DrawCol(win,x+colW*3,     y,rh,colW,InpTF4,V4,d4,"d");
   DrawCol(win,x+colW*4,     y,rh,colW,InpTF5,V5,d5,"e");
   string up=ShortToString(0x25B2), dn=ShortToString(0x25BC);
   Lbl(PPFX+"leg",win,x,y+rh*9,
       " verde=forca verm=fraqueza cinza=box | verde+"+dn+"=exaustao cinza+"+up+"=expansao",
       C'150,150,150');
   // aviso no tom do rodape do CSSM ("contexto, nao e sinal de entrada")
   Lbl(PPFX+"leg2",win,x,y+rh*10,
       " ciclo=LEITURA, nao sinal (a19: 40% falsa exaustao; a20: confluencia MTF nula)",
       C'150,120,120');
}
//+------------------------------------------------------------------+
//| v2.33: leitura pontual dos buffers plotados (so p/ visual).      |
double BufAt(int c,int idx)
{
   switch(c)
   {
      case 0: return B0[idx]; case 1: return B1[idx];
      case 2: return B2[idx]; case 3: return B3[idx];
      case 4: return B4[idx]; case 5: return B5[idx];
      case 6: return B6[idx]; case 7: return B7[idx];
   }
   return EMPTY_VALUE;
}
//+------------------------------------------------------------------+
//| v2.33: rotulos na ponta das linhas (moeda + valor) — herdado do  |
//| CSSM v1.10, com o mesmo anti-colisao. Puramente visual: le os    |
//| buffers ja plotados, nao recalcula nada.                         |
void DrawEndLabels(int win)
{
   string nmp=PFX+"endPAR";
   if(!InpEndLabels)
   {
      for(int c=0;c<8;c++)
         if(ObjectFind(0,PFX+"end"+cur[c])>=0) ObjectDelete(0,PFX+"end"+cur[c]);
      if(ObjectFind(0,nmp)>=0) ObjectDelete(0,nmp);
      return;
   }
   int total=ArraySize(B0); if(total<1) return;
   int endIdx=total-1-gReplayBars; if(endIdx<0) return;         // v2.34: borda do replay
   datetime tEnd=iTime(_Symbol,_Period,gReplayBars)+PeriodSeconds(_Period);

   // modo single: um rotulo so, na ponta da linha do PAR
   if(gSingle)
   {
      for(int c=0;c<8;c++)
         if(ObjectFind(0,PFX+"end"+cur[c])>=0) ObjectDelete(0,PFX+"end"+cur[c]);
      int iBase=-1,iQuote=-1; GetPairCurrencies(iBase,iQuote);
      double vp=Bpar[endIdx];
      if(vp==EMPTY_VALUE || iBase<0 || iQuote<0)
      { if(ObjectFind(0,nmp)>=0) ObjectDelete(0,nmp); return; }
      if(ObjectFind(0,nmp)<0)
      {
         ObjectCreate(0,nmp,OBJ_TEXT,win,tEnd,vp);
         ObjectSetString (0,nmp,OBJPROP_FONT,"Consolas");
         ObjectSetInteger(0,nmp,OBJPROP_ANCHOR,ANCHOR_LEFT);
         ObjectSetInteger(0,nmp,OBJPROP_SELECTABLE,false);
      }
      ObjectSetInteger(0,nmp,OBJPROP_TIME,tEnd);
      ObjectSetDouble (0,nmp,OBJPROP_PRICE,vp);
      ObjectSetString (0,nmp,OBJPROP_TEXT,
          " "+cur[iBase]+"/"+cur[iQuote]+StringFormat(" %+.2f",vp));
      ObjectSetInteger(0,nmp,OBJPROP_FONTSIZE,InpFont);
      ObjectSetInteger(0,nmp,OBJPROP_COLOR,clrWhiteSmoke);
      return;
   }
   if(ObjectFind(0,nmp)>=0) ObjectDelete(0,nmp);

   double v[8]; bool show[8];
   for(int c=0;c<8;c++)
   {
      v[c]=BufAt(c,endIdx);
      show[c]=(!gHide[c] && cnt[c]>0 && v[c]!=EMPTY_VALUE);
      if(!show[c] && ObjectFind(0,PFX+"end"+cur[c])>=0)
         ObjectDelete(0,PFX+"end"+cur[c]);
   }
   // anti-colisao: ordena por valor desc e impoe separacao minima
   // vertical (altura do texto convertida p/ unidades da janela)
   int ord[8]; for(int i=0;i<8;i++) ord[i]=i;
   for(int i=0;i<7;i++) for(int j=i+1;j<8;j++)
      if(v[ord[j]]>v[ord[i]]){ int t=ord[i]; ord[i]=ord[j]; ord[j]=t; }
   int hpx=(int)ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS,win);
   double range=2.0*InpScaleMax;
   double minSep=(hpx>0)? range*(InpFont+5)/(double)hpx : 0.05;

   double prevY=0; bool first=true;
   for(int r=0;r<8;r++)
   {
      int c=ord[r]; if(!show[c]) continue;
      double want=v[c];
      if(!first && prevY-want<minSep) want=prevY-minSep;
      prevY=want; first=false;
      string nm=PFX+"end"+cur[c];
      if(ObjectFind(0,nm)<0)
      {
         ObjectCreate(0,nm,OBJ_TEXT,win,tEnd,want);
         ObjectSetString (0,nm,OBJPROP_FONT,"Consolas");
         ObjectSetInteger(0,nm,OBJPROP_ANCHOR,ANCHOR_LEFT);
         ObjectSetInteger(0,nm,OBJPROP_SELECTABLE,false);
      }
      ObjectSetInteger(0,nm,OBJPROP_TIME,tEnd);
      ObjectSetDouble (0,nm,OBJPROP_PRICE,want);
      ObjectSetString (0,nm,OBJPROP_TEXT," "+cur[c]+StringFormat(" %+.2f",v[c]));
      ObjectSetInteger(0,nm,OBJPROP_FONTSIZE,InpFont);
      ObjectSetInteger(0,nm,OBJPROP_COLOR,colArr[c]);
   }
}
//+------------------------------------------------------------------+
//| v2.33 — Aba MATRIZ 8x8 (botao MTX), layout do CSSM v1.40.        |
//| Celula (a,b) = valor de slope TMA do PAR a/b (ComputePairVals),  |
//| orientado a->b, na ULTIMA BARRA FECHADA do TF das linhas.        |
//| Fundo verde/vermelho = par fora da box (limiar 0.20 do proprio   |
//| CSS, validado no a19 Q5); cinza = dentro; "?" = par sem simbolo. |
//| E a matriz do CSSM falando a lingua do CSS: nada de t-stat aqui. |
void DrawMatrix()
{
   if(!InpPanel || !InpMatrix) return;
   int win=ChartWindowFind(); if(win<0) return;

   ENUM_TIMEFRAMES tf=Rtf(InpLineTF);
   double pv[]; bool pok[];
   int good=ComputePairVals(tf,1,pv,pok);

   // mapa orientado (a,b): par a/b visto de a (b/a entra negado)
   double mval[64]; bool mok[64];
   for(int i=0;i<64;i++){ mval[i]=0.0; mok[i]=false; }
   for(int p=0;p<gPairsN;p++)
   {
      if(!pok[p]) continue;
      int a=gBaseIdx[p], b=gQuoteIdx[p];
      mval[a*8+b]= pv[p]; mok[a*8+b]=true;
      mval[b*8+a]=-pv[p]; mok[b*8+a]=true;
   }

   int rh=InpFont+9;
   int cellw=44, hdrw=36;
   int colW=hdrw+8*cellw+16;
   int cw=(int)ChartGetInteger(0,CHART_WIDTH_IN_PIXELS);
   int x=cw-InpPanelX-colW+6; if(x<6) x=6;
   int y=InpPanelY;

   Rect(MPFX+"bg",win,x-6,y-6,colW,rh*12+16,C'24,24,32');
   Lbl(MPFX+"hd",win,x,y,
       StringFormat("CSS MATRIZ 8x8  %s  (slope TMA do PAR, barra fechada)",
                    TfStr(tf)), clrWhiteSmoke);

   for(int b=0;b<8;b++)
      Lbl(MPFX+"ch"+(string)b,win,x+hdrw+b*cellw+8,y+rh,cur[b],colArr[b]);

   for(int a=0;a<8;a++)
   {
      int yy=y+rh*(a+2);
      Lbl(MPFX+"rh"+(string)a,win,x,yy+1,cur[a],colArr[a]);
      for(int b=0;b<8;b++)
      {
         string nc=MPFX+"c"+(string)a+"_"+(string)b;
         string nl=MPFX+"l"+(string)a+"_"+(string)b;
         int gx=x+hdrw+b*cellw;
         if(a==b)
         {
            Rect(nc,win,gx,yy,cellw-3,InpFont+6,C'30,30,38',C'30,30,38');
            Lbl(nl,win,gx+16,yy+1,"-",C'90,90,96');
            continue;
         }
         if(!mok[a*8+b])
         {
            Rect(nc,win,gx,yy,cellw-3,InpFont+6,C'40,40,46',C'40,40,46');
            Lbl(nl,win,gx+16,yy+1,"?",C'120,120,120');
            continue;
         }
         double vv=mval[a*8+b];
         color cbg; color ctx;
         if(vv>=InpBox)      { cbg=C'18,64,28';  ctx=clrWhite; }
         else if(vv<=-InpBox){ cbg=C'78,22,22';  ctx=clrWhite; }
         else                { cbg=C'38,38,46';  ctx=C'150,150,150'; }
         Rect(nc,win,gx,yy,cellw-3,InpFont+6,cbg,cbg);
         Lbl(nl,win,gx+3,yy+1,StringFormat("%+.2f",vv),ctx);
      }
   }

   // rodape: forte/fraca pela cesta (mesmo ComputeAt do painel, barra
   // fechada) — espelho do "lider" do rodape da matriz do CSSM
   string up=ShortToString(0x25B2), dn=ShortToString(0x25BC);
   double V[8]; int g=ComputeAt(tf,1,V);
   string foot="cesta indisponivel";
   if(g>0)
   {
      int hi=-1, lo=-1;
      for(int c=0;c<8;c++)
      {
         if(cnt[c]<=0) continue;
         if(hi<0 || V[c]>V[hi]) hi=c;
         if(lo<0 || V[c]<V[lo]) lo=c;
      }
      if(hi>=0 && lo>=0)
         foot=StringFormat("forte: %s %+.2f %s | fraca: %s %+.2f %s  (media da cesta, %d pares)",
              cur[hi],V[hi],up,cur[lo],V[lo],dn,good);
   }
   Lbl(MPFX+"ft",win,x,y+rh*10+4,foot,C'200,200,205');
   Lbl(MPFX+"ft2",win,x,y+rh*11+4,
       "verde/verm = par fora da box "+DoubleToString(InpBox,2)+
       " | leitura descritiva, nao e sinal",
       C'150,120,120');
}
//+------------------------------------------------------------------+
//| Alertas: dispara quando uma moeda CRUZA a box (entra/sai).       |
//| Usa o TF das linhas (V do grafico). So na barra fechada.         |
void CheckAlerts(const double &V[])
{
   if(!InpAlerts) return;
   for(int c=0;c<8;c++)
   {
      bool fora = (MathAbs(V[c])>=InpBox);
      if(gAlertInit && fora && !gBoxPrev[c])
      {
         // cruzou para FORA da box agora
         if(V[c]>0)
            Alert(StringFormat("CSS %s: %s SAIU p/ CIMA da box (+%.2f) = forca",
                  _Symbol, cur[c], V[c]));
         else
            Alert(StringFormat("CSS %s: %s SAIU p/ BAIXO da box (%.2f) = fraqueza",
                  _Symbol, cur[c], V[c]));
      }
      gBoxPrev[c]=fora;
   }
   gAlertInit=true;
}

bool Compute()
{
   // v2.34: deslocamento do replay em barras do grafico (para o plot).
   // Deriva de gReplayTime (tempo absoluto) a cada render, entao o replay
   // fica CONGELADO no instante mesmo quando novas barras vao surgindo.
   if(gReplayTime>0)
   {
      gReplayBars=iBarShift(_Symbol,_Period,gReplayTime,false);
      if(gReplayBars<0) gReplayBars=0;
      int cap=ArraySize(B0)-2; if(cap<0) cap=0;
      if(gReplayBars>cap) gReplayBars=cap;
   }
   else gReplayBars=0;

   bool ok = ComputeSeries();
   double V1[8],V2[8],V3[8];
   int g1=ComputeNow(Rtf(InpTF1),V1);
   int g2=ComputeNow(Rtf(InpTF2),V2);
   int g3=ComputeNow(Rtf(InpTF3),V3);
   double V4[8],V5[8];
   int g4=ComputeNow(Rtf(InpTF4),V4);
   int g5=ComputeNow(Rtf(InpTF5),V5);
   // Alertas usam o TF do grafico (coluna 1 do painel = mais rapido)
   double Vlinha[8]; ComputeNow(Rtf(InpLineTF),Vlinha);
   CheckAlerts(Vlinha);
   int win=ChartWindowFind();
   if(win>=0){ DrawBox(win); DrawBtn(win); DrawEndLabels(win); }
   // v2.34: marcador vertical do instante do replay (todas as janelas)
   if(gReplayTime>0)
   {
      string vn=PFX+"rvline";
      if(ObjectFind(0,vn)<0) ObjectCreate(0,vn,OBJ_VLINE,0,gReplayTime,0);
      ObjectSetInteger(0,vn,OBJPROP_TIME,gReplayTime);
      ObjectSetInteger(0,vn,OBJPROP_COLOR,clrGoldenrod);
      ObjectSetInteger(0,vn,OBJPROP_STYLE,STYLE_DASH);
      ObjectSetInteger(0,vn,OBJPROP_WIDTH,1);
      ObjectSetInteger(0,vn,OBJPROP_BACK,true);
      ObjectSetInteger(0,vn,OBJPROP_SELECTABLE,false);
   }
   else if(ObjectFind(0,PFX+"rvline")>=0) ObjectDelete(0,PFX+"rvline");
   // v2.33: aba MATRIZ alterna com o painel-normal (infra do CSSM);
   // ao trocar de vista, apaga so o grupo de objetos da outra
   static int prevView=-1;                  // 0 painel, 1 matriz
   int view=(gMtx && InpMatrix)?1:0;
   if(prevView!=-1 && prevView!=view)
      ObjectsDeleteAll(0,(view==1)?PPFX:MPFX);
   prevView=view;
   if(view==1) DrawMatrix();
   else        DrawPanel(V1,V2,V3,V4,V5);
   bool ready = ok && g1>0 && g2>0 && g3>0;
   Comment(ready ? "" : StringFormat("Slope Strength carregando... %s:%d %s:%d %s:%d  linhas:%s",
           TfStr(InpTF1),g1,TfStr(InpTF2),g2,TfStr(InpTF3),g3, ok?"ok":"..."));
   ChartRedraw();
   return ready;
}
//+------------------------------------------------------------------+
int OnInit()
{
   SetIndexBuffer(0,B0,INDICATOR_DATA); SetIndexBuffer(1,B1,INDICATOR_DATA);
   SetIndexBuffer(2,B2,INDICATOR_DATA); SetIndexBuffer(3,B3,INDICATOR_DATA);
   SetIndexBuffer(4,B4,INDICATOR_DATA); SetIndexBuffer(5,B5,INDICATOR_DATA);
   SetIndexBuffer(6,B6,INDICATOR_DATA); SetIndexBuffer(7,B7,INDICATOR_DATA);
   SetIndexBuffer(8,Bpar,INDICATOR_DATA);
   SetIndexBuffer(9,ColPar,INDICATOR_COLOR_INDEX);
   // v2.30: dpeso por moeda (USD..NZD) p/ iCustom — ler com shift>=1
   SetIndexBuffer(10,D0,INDICATOR_CALCULATIONS);
   SetIndexBuffer(11,D1s,INDICATOR_CALCULATIONS);
   SetIndexBuffer(12,D2,INDICATOR_CALCULATIONS);
   SetIndexBuffer(13,D3,INDICATOR_CALCULATIONS);
   SetIndexBuffer(14,D4,INDICATOR_CALCULATIONS);
   SetIndexBuffer(15,D5,INDICATOR_CALCULATIONS);
   SetIndexBuffer(16,D6,INDICATOR_CALCULATIONS);
   SetIndexBuffer(17,D7,INDICATOR_CALCULATIONS);
   PlotIndexSetDouble(8,PLOT_EMPTY_VALUE,EMPTY_VALUE);
   for(int i=0;i<8;i++){ gBoxPrev[i]=false; gHide[i]=false; gRowCur[i]=i; }
   for(int p=0;p<8;p++){ PlotIndexSetInteger(p,PLOT_LINE_WIDTH,InpWidth);
                         PlotIndexSetString(p,PLOT_LABEL,cur[p]);
                         PlotIndexSetDouble(p,PLOT_EMPTY_VALUE,EMPTY_VALUE); }
   ArrayInitialize(cnt,0);

   bool seen[64]; for(int s=0;s<64;s++) seen[s]=false;
   int total=SymbolsTotal(false);
   for(int s=0;s<total;s++)
   {
      string sym=SymbolName(s,false);
      int bi=CurIdx(SymbolInfoString(sym,SYMBOL_CURRENCY_BASE));
      int qi=CurIdx(SymbolInfoString(sym,SYMBOL_CURRENCY_PROFIT));
      if(bi<0||qi<0||bi==qi) continue;
      int key=(bi<qi)?bi*8+qi:qi*8+bi;
      if(seen[key]) continue;
      if(!SymbolSelect(sym,true)) continue;
      int n=gPairsN+1;
      ArrayResize(gPair,n); ArrayResize(gBaseIdx,n); ArrayResize(gQuoteIdx,n);
      gPair[gPairsN]=sym; gBaseIdx[gPairsN]=bi; gQuoteIdx[gPairsN]=qi;
      cnt[bi]++; cnt[qi]++; gPairsN++; seen[key]=true;
   }
   Print("CurrencySlopeStrength: ",gPairsN," pares detectados.");

   IndicatorSetInteger(INDICATOR_LEVELS,0);
   IndicatorSetDouble(INDICATOR_MINIMUM,-InpScaleMax);
   IndicatorSetDouble(INDICATOR_MAXIMUM, InpScaleMax);
   IndicatorSetString(INDICATOR_SHORTNAME,"Currency Slope Strength (TMA)");
   IndicatorSetInteger(INDICATOR_DIGITS,3);
   EventSetTimer(2);
   return INIT_SUCCEEDED;
}
//+------------------------------------------------------------------+
void OnDeinit(const int reason){ EventKillTimer(); Comment(""); ObjectsDeleteAll(0,PFX); }
//+------------------------------------------------------------------+
//+------------------------------------------------------------------+
//| Export: serie da MESMA forca do ComputeAt p/ shifts 1..SE_HIST     |
//| (barras fechadas), numa passada por par: CopyClose/TMA/norm UMA  |
//| vez e o z por shift — formula IDENTICA, so o laco muda de lugar. |
//| norm e TMA independem do kShift no ComputeAt (ATRrel/Vol ancoram |
//| no indice 0 com janela fixa), entao 1 norm por par reproduz      |
//| ComputeAt(tf,k) para todo k. out achatado: out[c*SE_HIST+j],     |
//| j=0 = mais antigo (shift SE_HIST) ... j=SE_HIST-1 (shift 1).     |
//+------------------------------------------------------------------+
#define SE_HIST 500

int SE_ComputeSeries(ENUM_TIMEFRAMES tf, double &out[], long &tt[])
{
   int N = SE_HIST;
   ArrayResize(out, 8*N); ArrayInitialize(out, 0.0);
   ArrayResize(tt, N);    ArrayInitialize(tt, 0);
   double acc[]; ArrayResize(acc, 8*N); ArrayInitialize(acc, 0.0);

   int W = 2*InpMAPeriod + InpSlope + MathMax(InpVolWin,InpATRPeriod) + 16;  // mesmo W do ComputeAt
   int WN = W + N;
   double rs = MathSqrt((double)InpSlope);
   datetime anchor=AnchorTime();
   bool useAnchor=((InpSyncBars && !gExportLive) || gReplayTime>0) && anchor>0;

   int good=0;
   for(int p=0;p<gPairsN;p++)
   {
      double cl[]; ArraySetAsSeries(cl,true);
      int copied;
      if(useAnchor) copied=CopyClose(gPair[p],tf,anchor,WN,cl);
      else          copied=CopyClose(gPair[p],tf,0,WN,cl);
      if(copied < InpMAPeriod+InpSlope+1+3) continue;
      double norm;
      if(InpUseATR) norm=ATRrel(cl,copied,InpATRPeriod)*rs;
      else          norm=Vol(cl, MathMin(InpVolWin,copied-1))*rs;
      double tma[]; TMA(cl,copied,InpMAPeriod,tma);
      good++;
      for(int k=1;k<=N;k++)
      {
         if(k+InpSlope>copied-1) continue;
         double prev=tma[k+InpSlope]; if(prev==0) continue;
         double price=cl[k]; if(price==0) continue;
         double z=((tma[k]-prev)/price)/(norm+1e-12);
         double v=Clamp(z*InpScale,-(InpScaleMax-0.02),(InpScaleMax-0.02));
         int j=N-k;
         acc[gBaseIdx[p]*N+j]  += v;
         acc[gQuoteIdx[p]*N+j] -= v;
      }
   }
   for(int c=0;c<8;c++)
      for(int j=0;j<N;j++)
         out[c*N+j]=(cnt[c]>0)?acc[c*N+j]/cnt[c]:0;

   // tempos das barras fechadas (o 1o par detectado da a grade do TF)
   if(gPairsN>0)
   {
      datetime tArr[]; ArraySetAsSeries(tArr,true);
      int ct;
      if(useAnchor) ct=CopyTime(gPair[0],tf,anchor,N+1,tArr);
      else          ct=CopyTime(gPair[0],tf,0,N+1,tArr);
      for(int k=1;k<=N;k++) if(k<ct) tt[N-k]=(long)tArr[k];
   }
   return good;
}

//+------------------------------------------------------------------+
//| Export: exporta forca por moeda nos 5 TFs do painel + direcao (k=3) |
//| + serie historica (SE_HIST barras fechadas) p/ plotar as linhas. |
//| Barra FECHADA (kShift=1), mesma formula do painel. Nao exporta   |
//| em replay (valores ancorados no passado).                        |
//+------------------------------------------------------------------+
void SE_ExportCSS()
{
   if(gReplayTime > 0) return;
   gExportLive = true;   // cada TF na própria barra atual (independe do gráfico)
   // M5/M15/M30 fixos no export + os 5 TFs do painel (sem duplicar)
   ENUM_TIMEFRAMES want[8], tfs[8]; int ntf = 0;
   want[0]=PERIOD_M5; want[1]=PERIOD_M15; want[2]=PERIOD_M30;
   want[3]=InpTF1; want[4]=InpTF2; want[5]=InpTF3; want[6]=InpTF4; want[7]=InpTF5;
   for(int i = 0; i < 8; i++)
   {
      bool dup = false;
      for(int j2 = 0; j2 < ntf; j2++) if(tfs[j2] == want[i]) dup = true;
      if(!dup) tfs[ntf++] = want[i];
   }
   string body = "";
   for(int t = 0; t < ntf; t++)
   {
      double V[8]; int dir[8]; ArrayInitialize(V, 0);
      int good = ComputeAt(tfs[t], 1, V);
      if(!PhaseDir(tfs[t], dir)) for(int c=0;c<8;c++) dir[c]=0;
      string vals = "", dirs = "";
      for(int c = 0; c < 8; c++)
      {
         if(c > 0) { vals += ","; dirs += ","; }
         vals += "\"" + cur[c] + "\":" + SE_Num(V[c], 4);
         dirs += "\"" + cur[c] + "\":" + IntegerToString(dir[c]);
      }

      double serie[]; long st[];
      SE_ComputeSeries(tfs[t], serie, st);
      string times = "", lines = "";
      for(int j = 0; j < SE_HIST; j++)
      {
         if(j > 0) times += ",";
         times += IntegerToString(st[j]);
      }
      for(int c = 0; c < 8; c++)
      {
         if(c > 0) lines += ",";
         string pts = "";
         for(int j = 0; j < SE_HIST; j++)
         {
            if(j > 0) pts += ",";
            pts += SE_Num(serie[c*SE_HIST+j], 3);
         }
         lines += "\"" + cur[c] + "\":[" + pts + "]";
      }

      if(body != "") body += ",";
      body += "{\"tf\":\"" + SE_TfName(tfs[t]) + "\",\"good\":" + IntegerToString(good) +
              ",\"vals\":{" + vals + "},\"dir\":{" + dirs + "}" +
              ",\"hist\":{\"t\":[" + times + "],\"vals\":{" + lines + "}}}";
   }
   string j = "{" + SE_Head() +
              ",\"box\":" + SE_Num(InpBox, 2) +
              ",\"scale_max\":" + SE_Num(InpScaleMax, 2) +
              ",\"tfs\":[" + body + "]}";
   SE_WriteJson("css_state.json", j);
   gExportLive = false;
}

void OnTimer()
{
   static int tr=0;
   if(!gReady){ gReady=Compute(); if(++tr>15) gReady=true; if(!gReady) return; }
   static datetime seLast=0;
   datetime now=TimeCurrent();
   if(now - seLast >= 2){ seLast = now; SE_ExportCSS(); }
}
//+------------------------------------------------------------------+
// v2.34: move o cursor de replay. barsDelta>0 = volta no tempo (mais
// antigo); <0 = avanca. Ancora por TEMPO absoluto p/ nao "escorregar"
// quando novas barras surgem. Chegou na barra 0 => volta ao vivo.
void ReplayStep(int barsDelta)
{
   int cur=(gReplayTime>0)? iBarShift(_Symbol,_Period,gReplayTime,false) : 0;
   int maxBack=Bars(_Symbol,_Period)-2; if(maxBack<1) maxBack=1;
   int ns=cur+barsDelta;
   if(ns<0) ns=0;
   if(ns>maxBack) ns=maxBack;
   if(ns<=0) gReplayTime=0;                       // ao vivo
   else      gReplayTime=iTime(_Symbol,_Period,ns);
}
void OnChartEvent(const int id, const long &lparam,
                  const double &dparam, const string &sparam)
{
   if(id!=CHARTEVENT_OBJECT_CLICK) return;

   // v2.34: barra de REPLAY
   if(sparam==PFX+"rvBB"||sparam==PFX+"rvB"||sparam==PFX+"rvF"||
      sparam==PFX+"rvFF"||sparam==PFX+"rvLive")
   {
      if(sparam==PFX+"rvBB")      ReplayStep(+InpReplayStep);
      else if(sparam==PFX+"rvB")  ReplayStep(+1);
      else if(sparam==PFX+"rvF")  ReplayStep(-1);
      else if(sparam==PFX+"rvFF") ReplayStep(-InpReplayStep);
      else                        gReplayTime=0;   // [LIVE]
      ObjectSetInteger(0,sparam,OBJPROP_STATE,false);
      gReady=false; Compute(); ChartRedraw();
      return;
   }

   // Botao linha unica
   if(sparam==PFX+"btnSingle")
   {
      gSingle = !gSingle;
      int win=ChartWindowFind();
      if(win>=0) DrawBtn(win);
      gReady=false; Compute(); ChartRedraw();
      return;
   }

   // v2.33: botao MTX — alterna painel-normal <-> matriz por par
   if(sparam==PFX+"btnMtx")
   {
      gMtx=!gMtx;
      ObjectSetInteger(0,sparam,OBJPROP_STATE,false);
      int win=ChartWindowFind();
      if(win>=0) DrawBtn(win);
      gReady=false; Compute(); ChartRedraw();
      return;
   }

   // Botao RESET: reexibe todas as moedas
   if(sparam==PFX+"btnReset")
   {
      for(int i=0;i<8;i++) gHide[i]=false;
      ObjectSetInteger(0,sparam,OBJPROP_STATE,false);
      gReady=false; Compute(); ChartRedraw(0);
      return;
   }

   // Clique num label da coluna A (PPFX+"a"+r): alterna a moeda daquela linha
   string prefA=PPFX+"a";
   if(StringFind(sparam,prefA)==0)
   {
      int r=(int)StringToInteger(StringSubstr(sparam,StringLen(prefA)));
      if(r>=0 && r<8)
      {
         int c=gRowCur[r];           // moeda que esta naquela linha
         if(c>=0 && c<8)
         {
            gHide[c]=!gHide[c];
            gReady=false; Compute(); ChartRedraw(0);
         }
      }
      return;
   }
}

int OnCalculate(const int rates_total,const int prev_calculated,
                const datetime &time[],const double &open[],const double &high[],
                const double &low[],const double &close[],const long &tick_volume[],
                const long &volume[],const int &spread[])
{
   static datetime lastBar=0;
   datetime t0[]; ArraySetAsSeries(t0,true);
   if(CopyTime(_Symbol,_Period,0,1,t0)<1) return rates_total;
   bool newbar=(t0[0]!=lastBar);
   if(prev_calculated>0 && !newbar && gReady) return rates_total;
   lastBar=t0[0];
   gReady=Compute();
   return rates_total;
}
//+------------------------------------------------------------------+