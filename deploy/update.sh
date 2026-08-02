#!/usr/bin/env bash
# Auto-deploy do FM App: puxa o branch de deploy do GitHub e reinicia o
# backend quando há novidade. Idempotente e seguro:
#   - --ff-only: nunca sobrescreve commits locais (se divergir, aborta e loga)
#   - reinicia só o backend (read-only; não segura posições)
#   - NÃO toca no MT5, nos indicadores nem em ordens: mudança em .mq5 é
#     apenas SINALIZADA (recompilar/re-anexar é manual e sensível)
# Rodado pelo timer systemd fm-app-update.timer (ver deploy/).
set -euo pipefail
export PATH="$HOME/.local/bin:/usr/bin:/bin:$PATH"   # git, uv, gh no timer

# o proprio script mora em <repo>/deploy/, entao o repo e o pai da pasta dele
# (funciona em qualquer caminho: ~/Documentos/fm-app no PC, ~/fm-app na VPS)
REPO="${FM_APP_REPO:-$(cd "$(dirname "$0")/.." && pwd)}"
SERVICE="${FM_APP_SERVICE:-fm-app.service}"
cd "$REPO"

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
GIT_TERMINAL_PROMPT=0 git fetch --quiet origin "$BRANCH"

LOCAL="$(git rev-parse HEAD)"
REMOTE="$(git rev-parse "origin/$BRANCH")"

if [ "$LOCAL" = "$REMOTE" ]; then
  echo "[update] já atualizado (${LOCAL:0:8})"
  exit 0
fi

CHANGED="$(git diff --name-only "$LOCAL" "$REMOTE")"
echo "[update] ${LOCAL:0:8} -> ${REMOTE:0:8}"

if ! git merge --ff-only --quiet "origin/$BRANCH"; then
  echo "[update] ABORTADO: commits locais divergentes (ff-only falhou). Resolva à mão."
  exit 1
fi

if echo "$CHANGED" | grep -qE '^backend/requirements'; then
  echo "[update] requirements mudaram — reinstalando deps"
  uv pip install -q -p "$REPO/backend/.venv/bin/python" -r "$REPO/backend/requirements-dev.txt"
fi

if echo "$CHANGED" | grep -qE '^(backend|frontend)/'; then
  echo "[update] reiniciando $SERVICE"
  systemctl --user restart "$SERVICE"
fi

if echo "$CHANGED" | grep -qE '^mql5/'; then
  echo "[update] ATENÇÃO: .mq5 mudou — recompile no MT5 e re-anexe. Nada aplicado no MT5."
fi

echo "[update] concluído em ${REMOTE:0:8}"
