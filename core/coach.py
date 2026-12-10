"""
Coach da sessão: os números que respondem "como foi" e "o que fazer".

  - Melhor volta, Volta teórica (soma dos melhores setores), Volta ideal (melhor passagem
    em cada curva), Meta realista e Nota de consistência (0–100).
  - Setores S1/S2/S3 volta a volta (divididos no fim das curvas mais perto de 1/3 e 2/3 da volta).
  - Mapa de foco: cada curva recebe um papel — TRABALHAR, REPETIR ou MANTER.

Tudo regra simples sobre os dados (sem IA), igual para MyChron e GoPro.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

FOCUS_WORK, FOCUS_REPEAT, FOCUS_KEEP = "trabalhar", "repetir", "manter"
FOCUS_LABEL = {FOCUS_WORK: "Trabalhar", FOCUS_REPEAT: "Repetir igual", FOCUS_KEEP: "Manter"}
FOCUS_HELP = {
    FOCUS_WORK: "onde está o tempo: mude algo aqui",
    FOCUS_REPEAT: "você já fez rápido, mas não toda volta: acerte a referência",
    FOCUS_KEEP: "está bom: continue igual",
}


def consistency_score(lap_times_s) -> int:
    """
    0–100 a partir do desvio-padrão das voltas comparáveis.
    ~0,1 s -> 88 · 0,2 s -> 78 · 0,3 s -> 69 · 0,5 s -> 54 · 1,0 s -> 29.
    """
    t = np.asarray(list(lap_times_s), float)
    if len(t) < 2:
        return 0
    sd = float(np.std(t, ddof=1))
    return int(round(100 * np.exp(-sd / 0.8)))


def score_label(score: int) -> str:
    if score >= 85:
        return "muito regular"
    if score >= 70:
        return "regular"
    if score >= 55:
        return "irregular"
    return "muito irregular"


def sector_bounds(corners, lap_len_m: float) -> list[float]:
    """Dois cortes (fim de S1 e de S2) no fim da curva mais perto de 1/3 e 2/3 da volta."""
    ends = sorted(c.end_m for c in corners if 0 < c.end_m < lap_len_m)
    out = []
    for frac in (1 / 3, 2 / 3):
        target = lap_len_m * frac
        cand = [e for e in ends if not out or e > out[-1] + lap_len_m * 0.1]
        out.append(min(cand, key=lambda e: abs(e - target)) if cand else target)
    if out[1] <= out[0]:
        out = [lap_len_m / 3, lap_len_m * 2 / 3]
    return out


def sector_table(stats, best_profile: pd.DataFrame, corners) -> tuple[pd.DataFrame, list[float]]:
    """Uma linha por volta comparável: S1, S2, S3 e tempo total (s)."""
    lap_len = float(best_profile["dist_m"].iloc[-1])
    b1, b2 = sector_bounds(corners, lap_len)
    rows = []
    for nlap, comp in stats.comparisons.items():
        d = comp.data
        t1, t2 = (float(np.interp(b, d["dist_m"], d["t_cmp"])) for b in (b1, b2))
        total = comp.cmp.lap_time_s
        rows.append({"lap": nlap, "S1": t1, "S2": t2 - t1, "S3": total - t2, "total": total})
    df = pd.DataFrame(rows).sort_values("lap").reset_index(drop=True)
    return df, [b1, b2]


def focus_roles(summary: pd.DataFrame, repeat: pd.DataFrame | None) -> dict[int, str]:
    """
    TRABALHAR: as 3 curvas com mais perda média (se perderem ao menos 0,04 s).
    REPETIR:   as outras com perda ≥ 0,04 s E sinal de inconsistência
               (frenagem variando ≥ 3 m ou mínima variando ≥ 4 km/h).
    MANTER:    o resto.
    """
    spread = repeat.set_index("corner")["dispersao_m"].to_dict() if repeat is not None else {}
    roles = {}
    s = summary.sort_values("perda_media_s", ascending=False).reset_index(drop=True)
    for i, r in s.iterrows():
        cn = int(r["corner"])
        loss = float(r["perda_media_s"])
        inconsistent = spread.get(cn, 0.0) >= 3.0 or float(r["variacao_minima_kmh"]) >= 4.0
        if i < 3 and loss >= 0.04:
            roles[cn] = FOCUS_WORK
        elif loss >= 0.04 and inconsistent:
            roles[cn] = FOCUS_REPEAT
        else:
            roles[cn] = FOCUS_KEEP
    return roles


@dataclass
class CoachSummary:
    best_s: float
    theoretical_s: float      # soma dos melhores S1+S2+S3
    ideal_s: float            # soma das melhores passagens por curva
    target_s: float           # meta realista para a próxima sessão
    consistency: int          # 0–100
    consistency_label: str
    sectors: pd.DataFrame
    bounds: list[float]
    best_sectors: dict[str, float]
    roles: dict[int, str]


def build_coach(ctx) -> CoachSummary | None:
    if not ctx.ready:
        return None
    if isinstance(ctx.extras.get("coach"), CoachSummary):
        return ctx.extras["coach"]
    stats = ctx.stats
    sectors, bounds = sector_table(stats, ctx.best_profile, ctx.corners)
    best_sec = {k: float(sectors[k].min()) for k in ("S1", "S2", "S3")}
    theoretical = sum(best_sec.values())
    ideal = stats.ideal_lap_s()
    best = ctx.best.lap_time_s
    potential = max(best - min(ideal, theoretical), 0.0)
    target = best - potential * 0.5           # metade do que já foi feito em pedaços: alcançável
    score = consistency_score([l.lap_time_s for l in ctx.comparable])
    rep = ctx.braking.repeatability() if ctx.braking else None
    out = CoachSummary(best, theoretical, ideal, target, score, score_label(score), sectors, bounds,
                       best_sec, focus_roles(stats.summary(), rep))
    ctx.extras["coach"] = out
    return out
