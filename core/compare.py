"""
Etapa 4 — Comparação de duas voltas e delta de tempo acumulado.

Ideia:
  1) As duas voltas são colocadas na MESMA régua de distância (de 0 até o comprimento
     da volta de referência). Como a distância medida varia alguns metros de volta para
     volta, a volta comparada é "esticada/encolhida" proporcionalmente.
  2) Em cada ponto da régua (a cada 1 m) descobrimos em que tempo cada volta passou ali.
  3) Delta = tempo da volta comparada − tempo da referência, naquele ponto.
       delta > 0  -> a volta comparada está PERDENDO tempo até ali
       delta < 0  -> está GANHANDO tempo
     A inclinação mostra onde: se o delta sobe num trecho, ali se perde tempo.
  4) No fim da volta, o delta é exatamente a diferença entre os tempos de volta.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.laps import lap_data
from core.models import Lap, Session

GRID_STEP_M = 1.0


@dataclass
class LapComparison:
    ref: Lap
    cmp: Lap
    data: pd.DataFrame   # colunas: dist_m, t_ref, t_cmp, delta_s, speed_ref, speed_cmp, rpm_ref, rpm_cmp

    @property
    def final_delta_s(self) -> float:
        return float(self.data["delta_s"].iloc[-1])

    def worst_stretches(self, n: int = 3, window_m: float = 50.0) -> pd.DataFrame:
        """
        Trechos de `window_m` metros onde a volta comparada mais perde tempo
        (prévia simples; a análise por curva vem nas Etapas 5–6).
        """
        d = self.data
        step = max(int(window_m / GRID_STEP_M), 1)
        gain = d["delta_s"].diff(step).shift(-step)  # quanto o delta cresce nos próximos X m
        rows, used = [], np.zeros(len(d), bool)
        for i in gain.sort_values(ascending=False).index:
            if len(rows) == n or pd.isna(gain[i]) or gain[i] <= 0:
                break
            if used[max(i - step, 0): i + step].any():
                continue
            used[i: i + step] = True
            rows.append({"de (m)": int(d.at[i, "dist_m"]),
                         "até (m)": int(min(d.at[i, "dist_m"] + window_m, d["dist_m"].iloc[-1])),
                         "tempo perdido (s)": round(float(gain[i]), 3)})
        return pd.DataFrame(rows)


def _monotonic_profile(df: pd.DataFrame, lap: Lap) -> pd.DataFrame:
    """
    Prepara uma volta para interpolação:
      - distância nunca diminui (corrige ruído);
      - remove pontos repetidos (kart parado);
      - acrescenta o ponto final exato (distância total, tempo de volta oficial).
    """
    cols = ["lap_dist_m", "lap_time_s", "speed_kmh"] + [c for c in ("rpm", "lat", "lon", "g_lat", "g_lon") if c in df]
    d = df[cols].copy()
    d["lap_dist_m"] = np.maximum.accumulate(d["lap_dist_m"].to_numpy())
    # A 1ª amostra vem até 1 intervalo (0,05 s) depois da linha: ela já está alguns
    # metros à frente. Corrigimos e acrescentamos o ponto exato da linha (0 m, 0 s).
    t0 = float(d["lap_time_s"].iloc[0])
    if t0 > 0:
        d["lap_dist_m"] += float(d["speed_kmh"].iloc[0]) / 3.6 * t0
        first = d.iloc[[0]].copy()
        first["lap_dist_m"], first["lap_time_s"] = 0.0, 0.0
        d = pd.concat([first, d], ignore_index=True)
    d = d.drop_duplicates("lap_dist_m", keep="first")
    end = d.iloc[[-1]].copy()
    end["lap_time_s"] = lap.lap_time_s
    end["lap_dist_m"] = lap.distance_m if lap.distance_m > d["lap_dist_m"].iloc[-1] else d["lap_dist_m"].iloc[-1] + 0.01
    return pd.concat([d, end], ignore_index=True)


def compare_laps(session: Session, ref: Lap, cmp: Lap, cmp_session: Session | None = None) -> LapComparison:
    """
    Compara `cmp` contra `ref` (normalmente a melhor volta).
    cmp_session -> a volta comparada vem de OUTRO arquivo (outro dia, outro piloto, o coach…).
    Mesma pista e mesma linha de chegada: a régua de distância continua valendo.
    """
    pr = _monotonic_profile(lap_data(session, ref), ref)
    pc = _monotonic_profile(lap_data(cmp_session or session, cmp), cmp)

    ref_len = float(pr["lap_dist_m"].iloc[-1])
    cmp_len = float(pc["lap_dist_m"].iloc[-1])
    pc["lap_dist_m"] = pc["lap_dist_m"] * (ref_len / cmp_len)  # mesma régua da referência

    grid = np.arange(0.0, ref_len, GRID_STEP_M)
    grid = np.append(grid, ref_len)

    def interp(p, col):
        return np.interp(grid, p["lap_dist_m"], p[col])

    out = pd.DataFrame({"dist_m": grid,
                        "t_ref": interp(pr, "lap_time_s"),
                        "t_cmp": interp(pc, "lap_time_s")})
    out["delta_s"] = out["t_cmp"] - out["t_ref"]
    out["speed_ref"] = interp(pr, "speed_kmh")
    out["speed_cmp"] = interp(pc, "speed_kmh")
    for ch in ("rpm", "lat", "lon", "g_lat", "g_lon"):  # lat/lon: posição no mapa; g: frenagem
        if ch in pr and ch in pc:
            out[f"{ch}_ref"] = interp(pr, ch)
            out[f"{ch}_cmp"] = interp(pc, ch)
    return LapComparison(ref=ref, cmp=cmp, data=out)


def lap_profile(session: Session, lap: Lap) -> pd.DataFrame:
    """
    Uma volta numa régua de 1 em 1 metro (mesmo formato da comparação, só com '_ref').
    Usado no mapa e nas métricas por curva.
    """
    p = _monotonic_profile(lap_data(session, lap), lap)
    total = float(p["lap_dist_m"].iloc[-1])
    grid = np.append(np.arange(0.0, total, GRID_STEP_M), total)
    out = pd.DataFrame({"dist_m": grid})
    for src, dst in (("lap_time_s", "t_ref"), ("speed_kmh", "speed_ref"), ("rpm", "rpm_ref"),
                     ("lat", "lat_ref"), ("lon", "lon_ref"), ("g_lat", "glat_ref"), ("g_lon", "glon_ref")):
        if src in p:
            out[dst] = np.interp(grid, p["lap_dist_m"], p[src])
    return out


def combined_best(comp: LapComparison, corners) -> dict:
    """
    "Volta combinada": em cada trecho (de pico a pico de velocidade, cobrindo a volta toda)
    fica a volta mais rápida das duas. Retorna o tempo e de quem é cada trecho.
    """
    d = comp.data
    dist, tr, tc = d["dist_m"].to_numpy(), d["t_ref"].to_numpy(), d["t_cmp"].to_numpy()
    total = float(dist[-1])
    cuts = [0.0] + [float(c.end_m) for c in corners if 0 < c.end_m < total] + [total]
    cuts = sorted(set(cuts))
    pieces, t = [], 0.0
    for a, b in zip(cuts[:-1], cuts[1:]):
        dr = float(np.interp(b, dist, tr) - np.interp(a, dist, tr))
        dc = float(np.interp(b, dist, tc) - np.interp(a, dist, tc))
        who = "ref" if dr <= dc else "cmp"
        t += min(dr, dc)
        pieces.append({"de_m": a, "ate_m": b, "ref_s": dr, "cmp_s": dc, "quem": who})
    return {"tempo_s": t, "trechos": pd.DataFrame(pieces)}
