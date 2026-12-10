"""
Planos do Volta Rápida — PROPOSTA de preços (em revisão; ver o plano de lançamento).
kind: "credits" = soma análises ao saldo (não vence) · "time" = análises ilimitadas até vencer.
apple/google = ids de produto a cadastrar na App Store Connect e no Google Play Console.
"""
FREE_CREDITS = 2   # análises grátis ao criar a conta (se a 1ª não agradar, ainda tem a 2ª)

PLANS = {
    "pacote5": {"name": "5 análises", "kind": "credits", "credits": 5, "days": 0, "price_brl": 39.90,
                "apple": "vr.pack5", "google": "vr_pack5", "badge": ""},
    "pacote10": {"name": "10 análises", "kind": "credits", "credits": 10, "days": 0, "price_brl": 69.90,
                 "apple": "vr.pack10", "google": "vr_pack10", "badge": ""},
    "pacote15": {"name": "15 análises", "kind": "credits", "credits": 15, "days": 0, "price_brl": 89.90,
                 "apple": "vr.pack15", "google": "vr_pack15", "badge": "menor preço por análise"},
    "semanal": {"name": "Semanal", "kind": "time", "credits": 0, "days": 7, "price_brl": 29.90,
                "apple": "vr.weekly", "google": "vr_weekly", "badge": "fim de semana de corrida"},
    "mensal": {"name": "Mensal", "kind": "time", "credits": 0, "days": 30, "price_brl": 69.90,
               "apple": "vr.monthly", "google": "vr_monthly", "badge": "mais escolhido"},
    "anual": {"name": "Anual", "kind": "time", "credits": 0, "days": 365, "price_brl": 599.90,
              "apple": "vr.yearly", "google": "vr_yearly", "badge": "R$ 50 por mês"},
}
