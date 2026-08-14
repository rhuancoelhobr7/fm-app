#!/usr/bin/env bash
# FM App - prepara uma VPS Linux (Debian/Ubuntu) pra rodar MT5 + backend
# headless. Idempotente: pode rodar de novo sem quebrar nada.
#
#   git clone https://github.com/rhuancoelhobr7/fm-app.git ~/fm-app
#   ~/fm-app/deploy/vps-setup.sh
#
# O que faz:
#   1. instala pacotes (wine, xvfb, x11vnc, openbox, git, python) via apt
#   2. liga o "linger" (servicos --user rodam sem voce estar logado por SSH)
#   3. cria a venv do backend e instala as deps
#   4. cria backend/.env com um API_TOKEN aleatorio (se ainda nao existir)
#   5. instala e liga os servicos systemd --user (backend, Xvfb, auto-update)
#
# O que NAO faz (e manual, ver docs/vps.md): instalar/logar o MT5, copiar e
# compilar os .mq5, anexar os indicadores, e subir o Tailscale.
#
# Variaveis:
#   SKIP_APT=1        pula a instalacao de pacotes
#   FM_ACCOUNT=main   id da conta (prefixo ~/.wine-<id>); default: main
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
UNITS="$HOME/.config/systemd/user"
ACCOUNT="${FM_ACCOUNT:-main}"
PREFIX="$HOME/.wine-$ACCOUNT"
FILES_DIR="$PREFIX/drive_c/Program Files/MetaTrader 5/MQL5/Files/app_state"

log() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

if [ "$(id -u)" -eq 0 ]; then
  cat >&2 <<'EOF'
vps-setup: nao rode como root. Crie um usuario normal e rode por ele:
    adduser fm && usermod -aG sudo fm && su - fm
(o MT5 e os servicos systemd --user sao daquele usuario)
EOF
  exit 1
fi

# ---- 1. pacotes ----------------------------------------------------------
if [ "${SKIP_APT:-0}" != "1" ]; then
  log "instalando pacotes (sudo apt)"
  sudo dpkg --add-architecture i386          # o instalador do MT5 e 32 bits
  sudo apt-get update -qq
  sudo apt-get install -y --no-install-recommends \
    wine wine64 wine32:i386 winbind cabextract \
    xvfb x11vnc openbox xdg-utils xdotool \
    git curl ca-certificates python3 python3-venv
else
  log "SKIP_APT=1 - pulando pacotes"
fi

# uv: o updater (deploy/update.sh) usa uv quando os requirements mudam
if ! command -v uv >/dev/null 2>&1; then
  log "instalando uv"
  curl -LsSf https://astral.sh/uv/install.sh | sh || echo "vps-setup: uv falhou (segue com venv padrao)"
fi
export PATH="$HOME/.local/bin:$PATH"

# ---- 2. linger: servicos --user sobem no boot, sem SSH aberto -------------
log "habilitando linger para $USER"
sudo loginctl enable-linger "$USER"

# ---- 3. venv do backend --------------------------------------------------
log "venv do backend"
if [ ! -x "$REPO/backend/.venv/bin/python" ]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv "$REPO/backend/.venv"
  else
    python3 -m venv "$REPO/backend/.venv"
  fi
fi
if command -v uv >/dev/null 2>&1; then
  uv pip install -q -p "$REPO/backend/.venv/bin/python" -r "$REPO/backend/requirements-dev.txt"
else
  "$REPO/backend/.venv/bin/pip" install -q -r "$REPO/backend/requirements-dev.txt"
fi

# ---- 4. .env -------------------------------------------------------------
if [ -f "$REPO/backend/.env" ]; then
  log ".env ja existe - mantido"
else
  log "criando backend/.env"
  TOKEN="$("$REPO/backend/.venv/bin/python" -c 'import secrets;print(secrets.token_urlsafe(32))')"
  cp "$REPO/backend/.env.example" "$REPO/backend/.env"
  python3 - "$REPO/backend/.env" "$FILES_DIR" "$TOKEN" <<'PY'
import sys, pathlib
env, files_dir, token = sys.argv[1], sys.argv[2], sys.argv[3]
p = pathlib.Path(env)
out = []
for line in p.read_text(encoding="utf-8").splitlines():
    if line.startswith("MT5_FILES_DIR="):
        line = f"MT5_FILES_DIR={files_dir}"
    elif line.startswith("API_TOKEN="):
        line = f"API_TOKEN={token}"
    elif line.startswith("MOCK="):
        line = "MOCK=0"
    out.append(line)
p.write_text("\n".join(out) + "\n", encoding="utf-8")
PY
  chmod 600 "$REPO/backend/.env"
fi

# ---- 5. servicos systemd --user -----------------------------------------
log "instalando servicos systemd --user em $UNITS"
mkdir -p "$UNITS"
for unit in fm-app.service fm-app-update.service fm-app-update.timer \
            fm-xvfb.service fm-x11vnc.service mt5-headless@.service; do
  # os templates trazem um caminho de exemplo do repo; troca pelo caminho real
  sed -E "s#(%h|/home/[^/ ]+)(/Documentos)?/fm-app#$REPO#g" \
    "$REPO/deploy/$unit" > "$UNITS/$unit"
done

systemctl --user daemon-reload
systemctl --user enable --now fm-xvfb.service
systemctl --user enable --now fm-app.service
systemctl --user enable --now fm-app-update.timer

cat <<EOF

== pronto (parte automatica)

  backend:   $(systemctl --user is-active fm-app.service)  -> http://127.0.0.1:8420
  display:   $(systemctl --user is-active fm-xvfb.service)  -> :99
  token:     grep API_TOKEN $REPO/backend/.env

Falta o MT5 (manual, ver docs/vps.md):
  1. ligue o VNC:  systemctl --user start fm-x11vnc
     e na SUA maquina: ssh -L 5900:localhost:5900 $USER@<ip-da-vps>
     cliente VNC -> localhost:5900
  2. instale o MT5 no prefixo da conta '$ACCOUNT':
     WINEPREFIX=$PREFIX DISPLAY=:99 wine ~/mt5setup.exe
     (marque instalacao em C:\\Program Files\\MetaTrader 5)
  3. logue na corretora com "salvar senha", copie/compile os .mq5,
     anexe os 3 _EXP num grafico e inicie o servico AccountExport
  4. deixe o terminal subindo sozinho:
     systemctl --user enable --now mt5-headless@$ACCOUNT
  5. desligue o VNC:  systemctl --user stop fm-x11vnc
  6. Tailscale:  curl -fsSL https://tailscale.com/install.sh | sh
                 sudo tailscale up
                 tailscale serve --bg --https=443 localhost:8420
EOF
