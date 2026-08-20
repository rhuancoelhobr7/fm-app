"""Presets de mesa — ponto de partida do formulário, não regra fechada.

Escolher um preset preenche os campos; tudo continua editável, porque mesa
muda regra sem avisar e o preset de hoje é o histórico de amanhã. **Confira
sempre no painel da mesa antes de solicitar saque.**

Preset novo = mais um dicionário aqui. Nada além disto precisa mudar: o motor
lê `rules` como dado.
"""
from __future__ import annotations

from typing import Any

PRESETS: list[dict[str, Any]] = [
    {
        "preset_id": "upcomers_oracle_payout",
        "preset_label": "Upcomers Oracle — ciclo de saque",
        "preset_note": "5 dias válidos com ≥0,5% cada, lucro ≥1% do saldo inicial "
                       "e melhor dia abaixo de 20% do lucro total. Dias em UTC.",
        "label": "Upcomers Oracle 50k",
        "firm": "Upcomers",
        "goal": "payout",
        "start_balance": 50000,
        "tz_offset_h": 0,
        "rules": {
            "profit_target_pct": None,
            "min_total_profit_pct": 1.0,
            "min_trading_days": 5,
            "min_day_profit_pct": 0.5,
            "consistency_max_day_pct": 20,
            "max_daily_loss_pct": 4,
            "max_total_loss_pct": 8,
            "drawdown_basis": "static",
            "deadline_days": None,
            "payout_cycle_days": 14,
        },
        "plan": {"daily_target": 300, "rr": 2, "max_risk_pct": 2},
    },
    {
        "preset_id": "duas_fases_f1",
        "preset_label": "Dois passos — fase 1 (8%)",
        "preset_note": "Formato mais comum do mercado: alvo de 8%, perda diária "
                       "de 5% e total de 10%, com mínimo de dias operados.",
        "label": "Desafio fase 1",
        "firm": "",
        "goal": "challenge",
        "start_balance": 50000,
        "tz_offset_h": 0,
        "rules": {
            "profit_target_pct": 8.0,
            "min_total_profit_pct": None,
            "min_trading_days": 5,
            "min_day_profit_pct": 0.5,
            "consistency_max_day_pct": None,
            "max_daily_loss_pct": 5.0,
            "max_total_loss_pct": 10.0,
            "drawdown_basis": "static",
            "deadline_days": None,
            "payout_cycle_days": None,
        },
        "plan": {"daily_target": 400, "rr": 2, "max_risk_pct": 1},
    },
    {
        "preset_id": "duas_fases_f2",
        "preset_label": "Dois passos — fase 2 (5%)",
        "preset_note": "Mesmas travas da fase 1 com alvo menor.",
        "label": "Desafio fase 2",
        "firm": "",
        "goal": "challenge",
        "start_balance": 50000,
        "tz_offset_h": 0,
        "rules": {
            "profit_target_pct": 5.0,
            "min_total_profit_pct": None,
            "min_trading_days": 5,
            "min_day_profit_pct": 0.5,
            "consistency_max_day_pct": None,
            "max_daily_loss_pct": 5.0,
            "max_total_loss_pct": 10.0,
            "drawdown_basis": "static",
            "deadline_days": None,
            "payout_cycle_days": None,
        },
        "plan": {"daily_target": 250, "rr": 2, "max_risk_pct": 1},
    },
    {
        "preset_id": "conta_real_trailing",
        "preset_label": "Conta financiada — drawdown trailing",
        "preset_note": "Sem alvo de lucro: o que existe é a trava. O piso do "
                       "trailing sobe junto com o pico e nunca desce, então um "
                       "dia bom APERTA a folga do dia seguinte.",
        "label": "Conta financiada",
        "firm": "",
        "goal": "payout",
        "start_balance": 50000,
        "tz_offset_h": 0,
        "rules": {
            "profit_target_pct": None,
            "min_total_profit_pct": 1.0,
            "min_trading_days": 5,
            "min_day_profit_pct": 0.5,
            "consistency_max_day_pct": None,
            "max_daily_loss_pct": 4.0,
            "max_total_loss_pct": 6.0,
            "drawdown_basis": "trailing",
            "deadline_days": None,
            "payout_cycle_days": 14,
        },
        "plan": {"daily_target": 300, "rr": 2, "max_risk_pct": 1},
    },
    {
        "preset_id": "vazio",
        "preset_label": "Em branco",
        "preset_note": "Só as travas de perda, para preencher do zero.",
        "label": "Novo desafio",
        "firm": "",
        "goal": "payout",
        "start_balance": 10000,
        "tz_offset_h": 0,
        "rules": {
            "profit_target_pct": None,
            "min_total_profit_pct": None,
            "min_trading_days": None,
            "min_day_profit_pct": None,
            "consistency_max_day_pct": None,
            "max_daily_loss_pct": 5.0,
            "max_total_loss_pct": 10.0,
            "drawdown_basis": "static",
            "deadline_days": None,
            "payout_cycle_days": None,
        },
        "plan": {"daily_target": 0, "rr": 2, "max_risk_pct": 1},
    },
]
