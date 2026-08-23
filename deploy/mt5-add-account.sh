#!/usr/bin/env bash
# FM App — prepara MAIS UM terminal MT5 (docs/setup.md §3b).
#
# Cada terminal vive no seu prefixo Wine e todos rodam ao mesmo tempo. Um
# terminal pode fazer os dois papeis, ou eles podem ficar separados:
#
#   --role both   (default) indicadores + conta + ordens no mesmo terminal
#   --role data   so os indicadores (css/ifm/atr) — o broker com mais historico
#   --role trade  so a conta e as ordens (AccountExport + OrderBridge)
#
# Metade de conta nao vai sozinha pro app. Se o OUTRO papel ja existe, diga de
# onde ele vem e a conta ja nasce pronta pra selecionar no seletor do topo:
#
#   --data-from <id|caminho>   (com --role trade) de onde vem css/ifm/atr
#   --trade-from <id|caminho>  (com --role data)  onde vao a conta e as ordens
#
#   deploy/mt5-add-account.sh brokerB "Broker B - 7788990"
#   deploy/mt5-add-account.sh corretora "Corretora X" --role trade --data-from main
#   deploy/mt5-add-account.sh dados "Broker A (dados)"     --role data
#   deploy/mt5-add-account.sh exec  "Broker B (execucao)"  --role trade
#   python3 deploy/add_account.py conta1 "Minha conta" --data-dir dados --trade-dir exec
#
# O que faz, sozinho:
#   1. cria o prefixo Wine ~/.wine-<id> (isolado do seu MT5 atual)
#   2. instala o MT5 nele (baixa o mt5setup.exe se preciso) — janela do
#      instalador: aceite o caminho padrao C:\Program Files\MetaTrader 5
#   3. copia do repo so os .mq5/.mqh que o PAPEL precisa
#   4. compila (MetaEditor, um por vez — dois juntos colidem)
#   5. acrescenta a conta no backend/accounts.json — com --role both, ou com
#      data/trade quando o --*-from disser onde esta a outra metade; sem ele,
#      so imprime o comando de ligar os dois (a conta e o par deles)
#   6. deixa o terminal subindo sozinho (autostart do desktop ou systemd)
#
# O que continua na sua mao (e GUI, nao tem como automatizar direito):
#   - logar na corretora, marcando "salvar senha"
#   - anexar o que o papel pede (o script imprime no fim)
#
# Variaveis:
#   FM_PREFIX=/caminho     prefixo Wine (default ~/.wine-<id>)
#   FM_INSTALLER=/x.exe    instalador local (default: baixa o oficial)
#   FM_AUTOSTART=desktop|systemd|headless|none   (default: detecta)
#   SKIP_INSTALL=1         pula o passo 2 (o MT5 ja esta no prefixo)
#   SKIP_COMPILE=1         pula o passo 4
#   FM_PREFIX_TIMEOUT=90   segundos de espera pelo prefixo ficar pronto
set -euo pipefail

ROLE=both
DATA_FROM=""
TRADE_FROM=""
ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --role) ROLE="${2:-}"; shift 2;;
    --role=*) ROLE="${1#*=}"; shift;;
    --data-from) DATA_FROM="${2:-}"; shift 2;;
    --data-from=*) DATA_FROM="${1#*=}"; shift;;
    --trade-from) TRADE_FROM="${2:-}"; shift 2;;
    --trade-from=*) TRADE_FROM="${1#*=}"; shift;;
    # opcao desconhecida morre aqui: engolida em silencio, ela viraria
    # <id>/<label> e o script faria a coisa errada sem avisar
    -*) echo "opcao desconhecida: $1 (esta versao conhece --role, --data-from, --trade-from)" >&2; exit 1;;
    *) ARGS+=("$1"); shift;;
  esac
done
case "$ROLE" in both|data|trade) ;; *) echo "--role deve ser both, data ou trade" >&2; exit 1;; esac
# cada --*-from completa o papel que ESTE terminal nao faz; no papel errado
# ele apontaria a conta pro terminal que acabamos de montar (silenciosamente)
[ -z "$DATA_FROM" ]  || [ "$ROLE" = trade ] || { echo "--data-from so faz sentido com --role trade (este terminal faria os dados)" >&2; exit 1; }
[ -z "$TRADE_FROM" ] || [ "$ROLE" = data ]  || { echo "--trade-from so faz sentido com --role data (este terminal faria as ordens)" >&2; exit 1; }
set -- "${ARGS[@]:-}"

ID="${1:-}"
[ -n "$ID" ] || { sed -n '3,21p' "$0"; exit 1; }
case "$ID" in *[!a-zA-Z0-9_-]*) echo "id invalido: use so letras/numeros/-/_" >&2; exit 1;; esac
LABEL="${2:-Conta $ID}"

REPO="$(cd "$(dirname "$0")/.." && pwd)"
PREFIX="${FM_PREFIX:-$HOME/.wine-$ID}"
MT5DIR="$PREFIX/drive_c/Program Files/MetaTrader 5"
FILES_DIR="$MT5DIR/MQL5/Files/app_state"
INSTALLER_URL="https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe"

log() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

command -v wine >/dev/null 2>&1 || { echo "wine nao encontrado no PATH" >&2; exit 1; }
if [ -z "${DISPLAY:-}" ] && [ -n "${FM_DISPLAY:-}" ]; then export DISPLAY="$FM_DISPLAY"; fi
export WINEPREFIX="$PREFIX"
export WINEDEBUG="${WINEDEBUG:--all}"

# ---- 1. prefixo ----------------------------------------------------------
# "existe" nao basta: o wineboot cria o drive_c logo no comeco, entao um
# prefixo interrompido no meio parece pronto e o resto do script quebra
# adiante, longe da causa. O system.reg so aparece no fim.
prefixo_pronto() { [ -f "$PREFIX/system.reg" ] && [ -d "$PREFIX/drive_c/windows/system32" ]; }

# ...mas "ainda nao esta pronto" nao e o mesmo que "deu errado": o wineboot
# volta 0 com a criacao rolando em segundo plano, e o `wineserver -w` abaixo
# nao segura nada quando o binario nao esta no PATH (o erro dele e engolido de
# proposito, pra falta de wineserver nao derrubar o script). Sem esta espera,
# prefixo perfeitamente bom era declarado FALHA — com a mensagem se
# contradizendo, "FALHOU (wineboot saiu com 0)".
esperar_prefixo() {
  n=0
  while [ "$n" -lt "${FM_PREFIX_TIMEOUT:-90}" ]; do
    if prefixo_pronto; then
      [ "$n" -eq 0 ] || echo "  prefixo assentou em ${n}s"
      return 0
    fi
    [ "$n" -ne 5 ] || echo "  esperando o Wine terminar de montar o prefixo..."
    sleep 1
    n=$((n + 1))
  done
  return 1
}

if prefixo_pronto; then
  log "prefixo ja existe: $PREFIX"
else
  if [ -d "$PREFIX/drive_c" ]; then
    log "prefixo pela METADE em $PREFIX — refazendo"
  else
    log "criando prefixo Wine: $PREFIX"
  fi
  # mscoree/mshtml vazios = pula os dialogos de Mono/Gecko; o MT5 nao usa
  # nenhum dos dois, e e ali que a criacao costuma travar ou baixar a toa
  WB_RC=0
  WINEDLLOVERRIDES="${WINEDLLOVERRIDES:-mscoree,mshtml=}" wineboot -u || WB_RC=$?
  wineserver -w 2>/dev/null || true      # espera o prefixo assentar
  if [ "$WB_RC" -ne 0 ] || ! esperar_prefixo; then
    echo >&2
    if [ "$WB_RC" -ne 0 ]; then
      echo "mt5-add-account: a criacao do prefixo FALHOU (wineboot saiu com $WB_RC)." >&2
      if [ "$WB_RC" -ge 128 ]; then
        echo "  Codigo >=128 = o processo foi MORTO por sinal $((WB_RC - 128))." >&2
        echo "  Sinal 9 quase sempre e falta de memoria. Confira:" >&2
        echo "    journalctl -k -n 50 | grep -i -E 'out of memory|killed process'" >&2
        echo "  Feche o que estiver pesado (navegador, outro MT5) e rode de novo." >&2
      fi
    else
      # o wineboot foi bem e mesmo assim faltou peca: dizer O QUE faltou, senao
      # a mensagem acusa o Wine de um erro que ele nao cometeu
      echo "mt5-add-account: o wineboot terminou OK, mas o prefixo nao ficou pronto" >&2
      echo "  em ${FM_PREFIX_TIMEOUT:-90}s. Falta:" >&2
      [ -f "$PREFIX/system.reg" ] || echo "    $PREFIX/system.reg" >&2
      [ -d "$PREFIX/drive_c/windows/system32" ] || echo "    $PREFIX/drive_c/windows/system32" >&2
      echo "  Disco cheio derruba a criacao no meio sem erro nenhum:" >&2
      echo "    df -h \"$HOME\"" >&2
      echo "  Maquina lenta? FM_PREFIX_TIMEOUT=300 da mais tempo." >&2
    fi
    echo "  Pra ver o erro cru do Wine:" >&2
    echo "    WINEPREFIX=$PREFIX WINEDEBUG=+err wineboot -u" >&2
    echo "  O prefixo pela metade nao atrapalha: rodar este script de novo refaz." >&2
    exit 1
  fi
fi

# ---- 2. MT5 --------------------------------------------------------------
if [ "${SKIP_INSTALL:-0}" = "1" ]; then
  log "SKIP_INSTALL=1 - pulando o instalador"
elif [ -f "$MT5DIR/terminal64.exe" ]; then
  log "MT5 ja instalado neste prefixo"
else
  INSTALLER="${FM_INSTALLER:-}"
  if [ -z "$INSTALLER" ]; then
    INSTALLER="${TMPDIR:-/tmp}/mt5setup.exe"
    [ -f "$INSTALLER" ] || { log "baixando o instalador do MT5"; curl -fLo "$INSTALLER" "$INSTALLER_URL"; }
  fi
  log "instalando o MT5 (aceite o caminho padrao na janela)"
  wine "$INSTALLER" || echo "mt5-add-account: instalador saiu com erro — confira a janela"
  [ -f "$MT5DIR/terminal64.exe" ] || {
    echo "mt5-add-account: terminal64.exe nao apareceu em $MT5DIR" >&2
    echo "  (instalou em outro caminho? rode de novo com FM_PREFIX/SKIP_INSTALL)" >&2
    exit 1; }
fi

# ---- 3. fontes MQL5 ------------------------------------------------------
log "copiando os .mq5/.mqh do repo (papel: $ROLE)"
# cada papel leva so o que usa: terminal de dados nao precisa do EA nem do
# servico de conta, e o de execucao nao precisa dos indicadores
INDICADORES="Indicators/CurrencySlopeStrength_v2_35_EXP.mq5
Indicators/IFM_EXP.mq5
Indicators/ATR_Orcamento_EXP.mq5"
EXECUCAO="Services/AccountExport.mq5
Experts/OrderBridge.mq5"
case "$ROLE" in
  data)  SRCS="Include/StateExport.mqh
$INDICADORES";;
  trade) SRCS="Include/StateExport.mqh
$EXECUCAO";;
  *)     SRCS="Include/StateExport.mqh
$INDICADORES
$EXECUCAO";;
esac
echo "$SRCS" | while IFS= read -r rel; do
  [ -n "$rel" ] || continue
  src="$REPO/mql5/$rel"
  [ -f "$src" ] || { echo "  faltando no repo: $rel" >&2; continue; }
  mkdir -p "$MT5DIR/MQL5/$(dirname "$rel")"
  cp -f "$src" "$MT5DIR/MQL5/$rel"
  echo "  $rel"
done

# ---- 4. compilar ---------------------------------------------------------
if [ "${SKIP_COMPILE:-0}" = "1" ]; then
  log "SKIP_COMPILE=1 - pulando a compilacao"
elif [ -f "$MT5DIR/MetaEditor64.exe" ]; then
  log "compilando (um por vez — dois juntos colidem)"
  cd "$MT5DIR"
  echo "$SRCS" | while IFS= read -r rel; do
    case "$rel" in *.mq5) ;; *) continue;; esac
    win_rel="MQL5\\$(echo "$rel" | tr '/' '\\')"
    printf '  %s ... ' "$rel"
    # /log grava o <arquivo>.log ao lado do .mq5 (UTF-16) — sem ele, erro de
    # compilacao nao deixa rastro nenhum pra conferir depois
    if wine MetaEditor64.exe /portable "/compile:$win_rel" /log >/dev/null 2>&1; then
      echo "ok"
    else
      echo "ERRO -> $MT5DIR/MQL5/${rel%.mq5}.log (UTF-16)"
    fi
    sleep 2
  done
  cd - >/dev/null
else
  echo "mt5-add-account: MetaEditor64.exe nao achado — compile na mao depois"
fi

# ---- 5. accounts.json ----------------------------------------------------
# So o terminal "both" e uma conta do app sozinho. Os papeis data/trade sao
# METADE de uma conta: ou o --*-from diz de onde vem a outra metade, ou quem
# registra e o add_account.py depois, ligando os dois.
ACC_RC=0
REGISTRADA=""
# o app_state so nasce quando o terminal exporta pela 1a vez; criar agora faz
# o add_account.py aceitar o caminho (ele confere se a pasta existe) e o
# backend ler "sem dados" em vez de derrubar a conta inteira
mkdir -p "$FILES_DIR"
if [ "$ROLE" = both ]; then
  log "registrando a conta no backend/accounts.json"
  python3 "$REPO/deploy/add_account.py" "$ID" "$LABEL" "$FILES_DIR" || ACC_RC=$?
  REGISTRADA="um terminal pros dois papeis"
elif [ -n "$DATA_FROM" ]; then
  log "registrando a conta (dados de '$DATA_FROM', ordens neste terminal)"
  python3 "$REPO/deploy/add_account.py" "$ID" "$LABEL" \
      --data-dir "$DATA_FROM" --trade-dir "$FILES_DIR" || ACC_RC=$?
  REGISTRADA="dados de '$DATA_FROM', conta e ordens aqui"
elif [ -n "$TRADE_FROM" ]; then
  log "registrando a conta (dados neste terminal, ordens em '$TRADE_FROM')"
  python3 "$REPO/deploy/add_account.py" "$ID" "$LABEL" \
      --data-dir "$FILES_DIR" --trade-dir "$TRADE_FROM" || ACC_RC=$?
  REGISTRADA="dados aqui, conta e ordens em '$TRADE_FROM'"
else
  log "papel '$ROLE': nada gravado no accounts.json ainda (falta o par)"
fi
# gravacao que falhou nao e conta registrada: sem isto o rodape mandaria
# procurar no seletor uma conta que o add_account.py recusou (id repetido)
[ "$ACC_RC" = 0 ] || REGISTRADA=""

# ---- 6. autostart --------------------------------------------------------
MODE="${FM_AUTOSTART:-}"
if [ -z "$MODE" ]; then
  if systemctl --user is-enabled fm-xvfb.service >/dev/null 2>&1; then MODE=headless; else MODE=desktop; fi
  echo "autostart: modo detectado = $MODE (FM_AUTOSTART muda)"
fi
case "$MODE" in
  desktop)
    mkdir -p "$HOME/.config/autostart"
    DESK="$HOME/.config/autostart/mt5-$ID.desktop"
    cat > "$DESK" <<EOF
[Desktop Entry]
Type=Application
Name=MT5 — $LABEL (FM App)
Comment=Sobe o terminal MT5 da conta $ID p/ exportar ao FM App
Exec=$REPO/deploy/mt5-launch.sh $PREFIX
Terminal=false
X-GNOME-Autostart-enabled=true
EOF
    log "autostart do desktop: $DESK"
    ;;
  systemd|headless)
    UNIT="mt5-terminal@.service"; [ "$MODE" = headless ] && UNIT="mt5-headless@.service"
    mkdir -p "$HOME/.config/systemd/user"
    sed -E "s#(%h|/home/[^/ ]+)(/Documentos)?/fm-app#$REPO#g" \
      "$REPO/deploy/$UNIT" > "$HOME/.config/systemd/user/$UNIT"
    systemctl --user daemon-reload
    if [ "$PREFIX" = "$HOME/.wine-$ID" ]; then
      systemctl --user enable --now "${UNIT%@.service}@$ID"
      log "servico: ${UNIT%@.service}@$ID"
    else
      log "prefixo fora do padrao ~/.wine-$ID — habilite a mao ou use FM_PREFIX padrao"
    fi
    ;;
  none) log "autostart: pulado (FM_AUTOSTART=none)" ;;
  *) echo "FM_AUTOSTART invalido: $MODE" >&2; exit 1 ;;
esac

if [ "$ACC_RC" != "0" ]; then
  if [ -n "$DATA_FROM" ]; then
    RETRY="--data-dir \"$DATA_FROM\" --trade-dir \"$FILES_DIR\""
  elif [ -n "$TRADE_FROM" ]; then
    RETRY="--data-dir \"$FILES_DIR\" --trade-dir \"$TRADE_FROM\""
  else
    RETRY="\"$FILES_DIR\""
  fi
  cat <<EOF

== ATENCAO: a conta NAO entrou no accounts.json (codigo $ACC_RC)
   nada foi sobrescrito. Veja a mensagem acima; pra atualizar uma conta que ja
   existe (preservando os demais campos):
     python3 $REPO/deploy/add_account.py "$ID" "$LABEL" $RETRY --force
EOF
fi

case "$ROLE" in
  data)  ANEXAR="anexe num grafico os 3 indicadores _EXP (este terminal so exporta dados;
     nao precisa de AccountExport nem OrderBridge)";;
  trade) ANEXAR="inicie o servico AccountExport (Navegador -> Servicos -> AccountExport ->
     Iniciar) e arraste o EA OrderBridge pra um grafico, com Algo Trading LIGADO
     (este terminal nao roda indicador nenhum)";;
  *)     ANEXAR="anexe num grafico os 3 indicadores _EXP e inicie o servico AccountExport
     (Navegador -> Servicos -> AccountExport -> Iniciar); OrderBridge so se for
     executar ordens nessa conta";;
esac

cat <<EOF

== falta so a parte de GUI (uma vez por terminal)

  1. abra o terminal:  $REPO/deploy/mt5-launch.sh "$PREFIX"
  2. logue na corretora marcando "salvar senha" (ele reconecta sozinho)
  3. $ANEXAR
  4. reinicie o backend p/ ele reler o accounts.json:
       systemctl --user restart fm-app

  exportando pra: $FILES_DIR
EOF

if [ -n "$REGISTRADA" ]; then
  echo "  no app, a conta \"$LABEL\" aparece no seletor do topo ($REGISTRADA)"
  if [ "$ROLE" = trade ]; then
    cat <<EOF

  Antes da 1a ordem de verdade: EXEC_ENABLED=1 no backend/.env (com 0 o app so
  faz dry-run), kill switch desligado no app, e confira no Config que a conta
  aparece conectada e com o login desta corretora.
EOF
  fi
elif [ -n "$DATA_FROM$TRADE_FROM" ]; then
  # o par ja foi dito; o que faltou foi a gravacao (veja o ATENCAO acima) —
  # repetir aqui "prepare os dois terminais" so confundiria
  echo "  o terminal esta pronto, mas a conta NAO entrou no accounts.json:"
  echo "  rode o comando do ATENCAO acima e reinicie o backend."
else
  cat <<EOF
  ATENCAO: papel '$ROLE' e METADE de uma conta. Depois de preparar os DOIS
  terminais, ligue-os numa conta so (os ids sao os que voce usou aqui):

    python3 $REPO/deploy/add_account.py conta1 "Minha conta" \\
        --data-dir <id-do-terminal-de-dados> --trade-dir <id-do-terminal-de-execucao>

  (ou, se o outro papel JA existe, refaca com --data-from/--trade-from e a
   conta ja nasce registrada)
EOF
fi
