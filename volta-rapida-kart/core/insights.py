"""
Leituras objetivas da sessão (regras fixas sobre os números, não IA).

Geram os textos curtos das telas: foco da próxima sessão, diagnóstico por curva,
foco de pilotagem (DNA) e a frase de resumo. Limiares ajustáveis abaixo.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_SPEED_KMH = 2.5     # mínima média abaixo da melhor passagem que vale apontar
BRAKE_SPREAD_M = 3.0    # dispersão do ponto de frenagem que vale apontar
EARLY_BRAKE_M = 3.0     # frenagem média mais cedo que vale apontar
EXIT_KMH = 1.5
LATE_ACCEL_M = 3.0


def _n(v, dec=2):
    return f"{v:.{dec}f}".replace(".", ",")


def diagnose(row: pd.Series, spread_m: float | None) -> tuple[str, str]:
    """
    (diagnóstico curto, onde está a perda) para uma curva do resumo.
    Ordem: primeiro as CAUSAS (frenagem irregular, frenagem cedo, aceleração tarde), depois o
    EFEITO (velocidade mínima menor). A velocidade mínima quase sempre cai quando a curva sai
    pior, então ela só é o diagnóstico quando nenhuma causa aparece nos números.
    """
    if spread_m is not None and spread_m >= BRAKE_SPREAD_M:
        return "Ponto de frenagem inconsistente", "na frenagem"
    if row["dif_frenagem_m"] <= -EARLY_BRAKE_M:
        return "Freando cedo demais", "na frenagem"
    if row["dif_aceleracao_m"] >= LATE_ACCEL_M:
        return "Saída lenta: acelera mais tarde", "na saída"
    if row["dif_minima_kmh"] <= -MIN_SPEED_KMH:
        return "Precisa de mais velocidade mínima", "no meio da curva"
    if row["dif_saida_kmh"] <= -EXIT_KMH:
        return "Saída lenta: menos velocidade na reta", "na saída"
    return "Execução varia volta a volta", "espalhada pelo trecho"


def plan(summary: pd.DataFrame, repeat: pd.DataFrame | None) -> list[dict]:
    """As 2 curvas para trabalhar + 1 para manter (a mais bem executada)."""
    spread = dict(zip(repeat["corner"], repeat["dispersao_m"])) if repeat is not None else {}
    items = []
    for _, r in summary.head(2).iterrows():
        d, where = diagnose(r, spread.get(r["corner"]))
        items.append({"kind": "work", "corner": int(r["corner"]), "label": r["curva"],
                      "gain": float(r["perda_media_s"]), "diag": d, "where": where})
    keep = summary.iloc[-1]
    items.append({"kind": "keep", "corner": int(keep["corner"]), "label": keep["curva"],
                  "gain": float(keep["perda_media_s"]),
                  "diag": f"A curva mais regular: só {_n(keep['perda_media_s'], 3)} s de variação média", "where": ""})
    return items


def driving_focus(repeat: pd.DataFrame | None, summary: pd.DataFrame) -> str:
    """Frase do 'foco de pilotagem' do DNA do piloto."""
    if repeat is not None and len(repeat):
        mean_spread = float(repeat["dispersao_m"].mean())
        worst = repeat.loc[repeat["dispersao_m"].idxmax()]
        if mean_spread >= 2.0:
            return (f"Sua velocidade estava lá; seus pontos de frenagem, não. Eles variaram "
                    f"<b>±{_n(mean_spread, 1)} m</b> volta a volta (<b>±{_n(worst['dispersao_m'], 1)} m na "
                    f"{worst['curva']}</b>). Fixe as referências de frenagem e a consistência vem junto.")
    top = summary.iloc[0]
    return (f"Frenagens regulares. O tempo está na velocidade mínima: na <b>{top['curva']}</b> as outras voltas passam "
            f"<b>{_n(abs(top['dif_minima_kmh']), 1)} km/h</b> mais lentas que a sua melhor passagem.")


def lead_sentence(median_s: float, ideal_s: float, summary: pd.DataFrame) -> str:
    top = summary.iloc[0]
    return (f"Você está a <b>{_n(median_s - ideal_s, 3)} s</b> do seu potencial nesta sessão (volta típica x volta ideal). "
            f"O maior pedaço está na <b>{top['curva']}</b>: ache {_n(top['perda_media_s'], 2)} s ali e o resto vem.")


def focus_banner(summary: pd.DataFrame, repeat: pd.DataFrame | None) -> str:
    top = summary.iloc[0]
    spread = dict(zip(repeat["corner"], repeat["dispersao_m"])) if repeat is not None else {}
    _, where = diagnose(top, spread.get(top["corner"]))
    return (f"Próxima sessão: trabalhe a <b>{top['curva']}</b>, que vale <b>{_n(top['perda_media_s'], 2)} s por volta</b> "
            f"em média contra a sua melhor passagem ali, a maior parte {where}.")
