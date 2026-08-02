#!/usr/bin/env sh
# FM App - display virtual (Xvfb) para rodar o MT5 numa VPS headless.
#
# O MT5 e um app grafico: sem monitor ele nao sobe. Numa VPS a gente da um
# X "de mentira" (Xvfb) so pra ele desenhar em memoria. Os indicadores/servico
# continuam calculando e exportando os JSONs normalmente.
#
# Um display so, compartilhado por TODOS os terminais (1 por conta) - assim o
# x11vnc mostra tudo numa tela unica quando voce precisa mexer na mao.
#
# Uso:   xvfb-launch.sh            (display :99, 1600x900)
#        FM_DISPLAY=:98 xvfb-launch.sh
# Normalmente rodado pelo servico deploy/fm-xvfb.service.
set -eu

DISP="${FM_DISPLAY:-:99}"
GEOM="${FM_GEOMETRY:-1600x900x24}"

command -v Xvfb >/dev/null 2>&1 || { echo "xvfb-launch: Xvfb nao instalado (apt install xvfb)" >&2; exit 1; }

Xvfb "$DISP" -screen 0 "$GEOM" -nolisten tcp &
XVFB_PID=$!
trap 'kill "$XVFB_PID" 2>/dev/null || true' INT TERM EXIT

# espera o socket do display aparecer (ate ~10s) antes de subir o WM
SOCK="/tmp/.X11-unix/X${DISP#:}"
i=0
while [ ! -e "$SOCK" ] && [ "$i" -lt 20 ]; do
  sleep 0.5
  i=$((i + 1))
done

# gerenciador de janelas: opcional, mas sem ele as janelas do MT5 nao movem
# nem minimizam quando voce entra pelo VNC. Usa o primeiro que existir.
for wm in openbox fluxbox icewm; do
  if command -v "$wm" >/dev/null 2>&1; then
    DISPLAY="$DISP" "$wm" &
    break
  fi
done

wait "$XVFB_PID"
