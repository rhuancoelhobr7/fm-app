# FM App

Painéis dos indicadores (CurrencySlopeStrength, IFM, ATR Orçamento), conta e
execução de cesta do MetaTrader 5 no celular, de qualquer lugar — via PWA +
FastAPI + Tailscale.

- **Como funciona / regras do projeto:** `CLAUDE.md`
- **Instalar do zero (Windows + Android):** `docs/setup-amigo.md` ← comece aqui
- **Referência de setup (inclui o caso Linux/Wine + iPhone):** `docs/setup.md`
- **Dev sem MT5 (modo mock):** `cd backend`, `MOCK=1` no `.env` e
  `python -m uvicorn app.main:app --reload --port 8420`

Cada pessoa roda a **própria instância** (própria máquina, própria conta MT5,
próprio token) — tudo isolado. As instâncias se atualizam sozinhas a partir do
GitHub (ver seção de auto-deploy no setup).

Fases 1–3 prontas (painéis read-only, conta rica, execução de cesta com
dry-run/kill switch/confirmação). Roadmap completo no `CLAUDE.md`.
