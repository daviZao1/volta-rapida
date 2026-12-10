"""
Planos do Volta Rápida. Valores de TESTE — os preços finais ainda serão definidos.
kind: "credits" = soma análises ao saldo (não vence) · "time" = análises ilimitadas até vencer.
Os ids de produto das lojas (apple/google) são os que serão cadastrados na App Store Connect e
no Google Play Console; payment_link = link de pagamento do site (Pix/cartão), se houver.
"""
FREE_CREDITS = 3

PLANS = {
    "pacote5": {"name": "Pacote 5 análises", "kind": "credits", "credits": 5, "days": 0, "price_brl": 29.90,
                "apple": "vr.pack5", "google": "vr_pack5", "badge": ""},
    "semanal": {"name": "Semanal", "kind": "time", "credits": 0, "days": 7, "price_brl": 19.90,
                "apple": "vr.weekly", "google": "vr_weekly", "badge": "fim de semana de corrida"},
    "mensal": {"name": "Mensal", "kind": "time", "credits": 0, "days": 30, "price_brl": 49.90,
               "apple": "vr.monthly", "google": "vr_monthly", "badge": "mais escolhido"},
    "anual": {"name": "Anual", "kind": "time", "credits": 0, "days": 365, "price_brl": 399.90,
              "apple": "vr.yearly", "google": "vr_yearly", "badge": "2 meses grátis"},
}
