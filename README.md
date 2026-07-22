# FM App

Painéis dos indicadores (CurrencySlopeStrength, IFM, ATR Orçamento) e conta do
MetaTrader 5 no iPhone, de qualquer lugar — via PWA + FastAPI + Tailscale.

- **Como funciona / regras do projeto:** `CLAUDE.md`
- **Instalação no PC + iPhone:** `docs/setup.md`
- **Dev sem MT5 (modo mock):** `cd backend && MOCK=1` no `.env` e
  `python -m uvicorn app.main:app --reload --port 8420`

Fase atual: **1 — somente leitura**. Roadmap completo no `CLAUDE.md`.
