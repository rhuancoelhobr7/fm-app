# FM App

Painéis dos indicadores (CurrencySlopeStrength, IFM, ATR Orçamento), conta e
execução de cesta do MetaTrader 5 no celular, de qualquer lugar — via PWA +
FastAPI + Tailscale.

- **Instalar do zero:** `docs/setup.md` (Windows/Linux + Android/iPhone)
- **Mapa do projeto (onde mexer pra cada coisa):** `docs/ARCHITECTURE.md`
- **Histórico de mudanças:** `CHANGELOG.md`
- **Como funciona / regras do projeto:** `CLAUDE.md`
- **Dev sem MT5 (modo mock):** `cd backend`, `MOCK=1` no `.env` e
  `python -m uvicorn app.main:app --reload --port 8420`

Cada instalação é **independente** (própria máquina, própria conta MT5, próprio
token) e se atualiza sozinha a partir do GitHub (seção 6 do setup).

Fases 1–3 prontas (painéis read-only, conta rica, execução de cesta com
dry-run/kill switch/confirmação). Roadmap completo no `CLAUDE.md`.
