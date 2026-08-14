#!/usr/bin/env sh
# FM App — sobe UM terminal MT5 num prefixo Wine proprio.
# Uma conta = um prefixo Wine = um terminal, cada um exportando pra sua
# propria pasta MQL5\Files\app_state (o backend le pela conta selecionada).
#
# Uso:  mt5-launch.sh <WINEPREFIX> [caminho/para/terminal64.exe]
# Ex.:  mt5-launch.sh "$HOME/.wine-brokerB"
#
# FM_MT5_CONFIG (opcional): caminho WINDOWS de um .ini de startup, repassado
# como /config: — e como ele pode conter Login/Password/Server, e o app usa
# isso pra trocar a conta do terminal (backend/app/mt5_switch.py).
#
# /portable => o MT5 guarda os dados na PROPRIA pasta de instalacao
# (Program Files\MetaTrader 5\MQL5\Files\...), isolando de qualquer outra
# instalacao — e por isso os files_dir do accounts.json apontam pra la.
set -eu

PREFIX="${1:?uso: mt5-launch.sh <WINEPREFIX> [terminal64.exe]}"
EXE="${2:-$PREFIX/drive_c/Program Files/MetaTrader 5/terminal64.exe}"

[ -d "$PREFIX" ] || { echo "mt5-launch: WINEPREFIX nao existe: $PREFIX" >&2; exit 1; }
[ -f "$EXE" ]    || { echo "mt5-launch: terminal64.exe nao encontrado: $EXE" >&2; exit 1; }

# VPS headless: nao ha sessao grafica, entao o display vem do Xvfb
# (fm-xvfb.service). Num desktop, DISPLAY ja vem preenchido e isto nao faz nada.
if [ -z "${DISPLAY:-}" ] && [ -n "${FM_DISPLAY:-}" ]; then
  export DISPLAY="$FM_DISPLAY"
fi
export WINEDEBUG="${WINEDEBUG:--all}"

export WINEPREFIX="$PREFIX"
if [ -n "${FM_MT5_CONFIG:-}" ]; then
  exec wine "$EXE" /portable "/config:$FM_MT5_CONFIG"
fi
exec wine "$EXE" /portable
