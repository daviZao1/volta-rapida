"""
Etapas 6 e 7 — Métricas por curva em todas as voltas comparáveis e resumo.

Todas as voltas comparáveis são comparadas contra a melhor volta, usando as MESMAS
curvas (posicionadas na melhor volta). Para cada volta e cada curva:
    brake_m    ponto de frenagem (m)          entry_kmh  velocidade ao começar a frear
    min_kmh    velocidade mínima              apex_m     onde acontece a mínima
    accel_m    ponto de aceleração (m)        exit_kmh   velocidade no fim do trecho
    time_s     tempo gasto no trecho          loss_s     tempo perdido vs a melhor volta

Os trechos das curvas cobrem a volta inteira (de pico a pico de velocidade), então a
soma dos tempos dos trechos = tempo de volta. Daí sai a VOLTA IDEAL: a soma da melhor
passagem de cada curva, mesmo que tenham sido em voltas diferentes.

As distâncias estão na régua da melhor volta (cada volta é ajustada para o mesmo
comprimento), então "freou 5 m antes" é comparável entre voltas.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.compare import compare_laps
from core.models import Lap, Session
from core.sections import Corner, corner_metrics

METRIC_COLS = ["brake_m", "entry_kmh", "min_kmh", "apex_m", "accel_m", "exit_kmh"]


@dataclass
class CornerStats:
    best: Lap
    corners: list[Corner]
    per_lap: pd.DataFrame       # uma linha por (volta, curva)
    comparisons: dict           # número da volta -> LapComparison contra a melhor

    # ------------------------------------------------------------------ Etapa 6
    def corner_table(self, corner_number: int) -> pd.DataFrame:
        """Todas as voltas comparáveis numa curva, da passagem mais rápida para a mais lenta."""
        t = self.per_lap[self.per_lap["corner"] == corner_number].copy()
        t["vs_ideal_s"] = t["time_s"] - t["time_s"].min()
        return t.sort_values("time_s").reset_index(drop=True)

    def loss_matrix(self) -> pd.DataFrame:
        """Tempo perdido vs a melhor volta: linhas = voltas, colunas = curvas."""
        m = self.per_lap.pivot(index="lap", columns="label", values="loss_s")
        return m[[c.label for c in self.corners]]

    # ------------------------------------------------------------------ Etapa 7
    def ideal_lap_s(self) -> float:
        """Volta ideal: soma da melhor passagem de cada curva."""
        return float(self.per_lap.groupby("corner")["time_s"].min().sum())

    def summary(self) -> pd.DataFrame:
        """
        Uma linha por curva, ordenada pela perda média (as que mais custam tempo primeiro).
          perda_media_s     quanto, em média, cada volta perde ali vs a MELHOR PASSAGEM da curva
          perda_vs_melhor_s média de tempo perdido vs a melhor volta (pode ser negativa)
          voltas_perdendo   em quantas voltas perdeu mais de 0,03 s vs a melhor volta
          dif_*             diferença média (voltas - melhor passagem) nas métricas da curva
        """
        rows = []
        for c in self.corners:
            t = self.per_lap[self.per_lap["corner"] == c.number]
            best_pass = t.loc[t["time_s"].idxmin()]
            others = t[t["lap"] != best_pass["lap"]]
            vs_best_lap = t[t["lap"] != self.best.number]["loss_s"]
            rows.append({
                "corner": c.number,
                "curva": c.label,
                "trecho (m)": f"{c.start_m:.0f}–{c.end_m:.0f}",
                "perda_media_s": float((t["time_s"] - best_pass["time_s"]).mean()),
                "perda_max_s": float((t["time_s"] - best_pass["time_s"]).max()),
                "perda_vs_melhor_s": float(vs_best_lap.mean()) if len(vs_best_lap) else 0.0,
                "voltas_perdendo": int((vs_best_lap > 0.03).sum()),
                "n_voltas": int(len(vs_best_lap)),
                "melhor_passagem_volta": int(best_pass["lap"]),
                "melhor_passagem_s": float(best_pass["time_s"]),
                "dif_frenagem_m": float((others["brake_m"] - best_pass["brake_m"]).mean()) if len(others) else 0.0,
                "dif_minima_kmh": float((others["min_kmh"] - best_pass["min_kmh"]).mean()) if len(others) else 0.0,
                "dif_aceleracao_m": float((others["accel_m"] - best_pass["accel_m"]).mean()) if len(others) else 0.0,
                "dif_saida_kmh": float((others["exit_kmh"] - best_pass["exit_kmh"]).mean()) if len(others) else 0.0,
                "variacao_minima_kmh": float(t["min_kmh"].max() - t["min_kmh"].min()),
            })
        return pd.DataFrame(rows).sort_values("perda_media_s", ascending=False).reset_index(drop=True)


def compute_corner_stats(session: Session, laps: list[Lap], best: Lap, corners: list[Corner]) -> CornerStats:
    """
    corners -> curvas posicionadas na MELHOR volta (core.track.corners_for_profile com o perfil da melhor).
    Só voltas com include=True (comparáveis) entram.
    """
    rows, comps = [], {}
    for lap in [l for l in laps if l.include]:
        comp = compare_laps(session, best, lap)
        comps[lap.number] = comp
        d = comp.data
        dist = d["dist_m"].to_numpy()
        speed = d["speed_cmp"].to_numpy()
        t = d["t_cmp"].to_numpy()
        delta = d["delta_s"].to_numpy()
        for c in corners:
            m = corner_metrics(dist, speed, c, time=t)
            loss = float(np.interp(c.end_m, dist, delta) - np.interp(c.start_m, dist, delta))
            rows.append({"lap": lap.number, "lap_time_s": lap.lap_time_s, "corner": c.number,
                         "label": c.label, **m, "loss_s": loss})
    return CornerStats(best=best, corners=corners, per_lap=pd.DataFrame(rows), comparisons=comps)
