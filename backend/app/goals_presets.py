"""Presets de mesa — ponto de partida do formulário, não regra fechada.

Escolher um preset preenche os campos; tudo continua editável, porque mesa
muda regra sem avisar e o preset de hoje é o histórico de amanhã. **Confira
sempre no painel da mesa antes de solicitar saque.**

Preset novo = mais um dicionário aqui. Nada além disto precisa mudar: o motor
lê `rules` como dado.

Os números do preset da Upcomers vieram da documentação pública da mesa
(agosto/2026). Regra de mesa muda sem aviso e sem changelog: se o painel
discordar daqui, **o painel está certo** — edite o desafio, que os campos são
todos editáveis.
"""
from __future__ import annotations

from typing import Any

PRESETS: list[dict[str, Any]] = [
    {
        "preset_id": "upcomers_oracle_instant",
        "preset_label": "Upcomers Oracle — instantâneo (50k)",
        "preset_note": "Conta financiada desde o dia 1: NÃO tem alvo de lucro, "
                       "só travas. Perda de 4% no dia (equity, contra o saldo "
                       "de abertura do dia), 5% total em drawdown TRAILING "
                       "(o piso sobe com o pico e nunca desce) e 2% por trade "
                       "— essa é quebra dura. Para sacar: 5 dias válidos com "
                       "≥0,5% cada e melhor dia abaixo de 20% do lucro do "
                       "ciclo. Dia da mesa = 00:00–23:59 UTC.",
        "label": "Upcomers Oracle 50k",
        "firm": "Upcomers",
        "goal": "payout",
        "start_balance": 50000,
        "tz_offset_h": 0,
        "rules": {
            # instantâneo não tem alvo: você já está financiado
            "profit_target_pct": None,
            "min_total_profit_pct": 1.0,
            "min_trading_days": 5,
            "min_day_profit_pct": 0.5,
            "consistency_max_day_pct": 20,
            "max_daily_loss_pct": 4,
            "max_total_loss_pct": 5,
            "max_trade_loss_pct": 2,
            # "Dynamic Risk Shield": o piso nasce 5% abaixo do saldo inicial e
            # sobe junto com o pico de equity. Um dia bom APERTA a folga do dia
            # seguinte — o contrário do que a intuição diz.
            "drawdown_basis": "trailing",
            "deadline_days": None,
            "payout_cycle_days": None,
        },
        # 0,6%/dia: 5 dias na meta dão 3% de lucro, o que deixa o teto da
        # consistência (20%) folgado. Mirar mais alto num dia só atrasa o saque.
        "plan": {"daily_target": 300, "rr": 2, "max_risk_pct": 1.5},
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
            "max_trade_loss_pct": None,
            "drawdown_basis": "trailing",
            "deadline_days": None,
            "payout_cycle_days": 14,
        },
        "plan": {"daily_target": 300, "rr": 2, "max_risk_pct": 1},
    },
    {
        "preset_id": "corretora_meta_lucro",
        "preset_label": "Corretora — meta de lucro (calendário)",
        "preset_note": "Conta própria, sem mesa: em vez de regras que reprovam, "
                       "um ALVO e um HORIZONTE. O app divide isso em meta do "
                       "dia, da semana e do mês, e mostra as duas leituras do "
                       "prazo: o ritmo planejado e o que falta por dia pra "
                       "chegar na data. Base do alvo: 'lucro' soma ao saldo, "
                       "'saldo' é a conta CHEGAR naquele número. Ritmo "
                       "'composto' faz a meta crescer junto com a conta — é o "
                       "que torna alvo grande possível a partir de conta "
                       "pequena. As travas de perda são opcionais aqui, mas "
                       "continuam valendo se você preenchê-las.",
        "label": "Meta de lucro",
        "firm": "",
        "goal": "profit",
        "start_balance": 10000,
        "tz_offset_h": 0,
        "target": {
            "amount": 100000,
            "basis": "balance",
            "months": 2,
            "end_date": "",
            "days_per_week": 5,
            "pace_mode": "linear",
        },
        "rules": {
            "profit_target_pct": None,
            "min_total_profit_pct": None,
            "min_trading_days": None,
            "min_day_profit_pct": None,
            "consistency_max_day_pct": None,
            "max_daily_loss_pct": None,
            "max_total_loss_pct": None,
            "drawdown_basis": "static",
            "deadline_days": None,
            "payout_cycle_days": None,
        },
        "plan": {"daily_target": 0, "rr": 2, "max_risk_pct": 1},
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
