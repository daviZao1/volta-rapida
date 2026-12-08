"""
Frenagem — zonas de frenagem por curva.

Desaceleração (g): canal de aceleração longitudinal do MyChron (GPS LonAcc), invertido
(positivo = freando). Sem esse canal, calculamos pela variação da velocidade:
a = v · dv/dx (as duas formas batem: correlação 0,98 no arquivo de exemplo).

Para cada curva:
  início da frenagem  onde a desaceleração passa de BRAKE_ON_G antes do pico
  fim da frenagem     onde ela cai abaixo de BRAKE_ON_G depois do pico (no máximo no ápice)
  distância           fim − início (m)            velocidade: entrada → mínima
  pico                maior desaceleração (g)     tempo até o pico e taxa de aplicação (g/s)
  frenagem combinada  trecho freando E virando ao mesmo tempo (|G lateral| > TRAIL_LAT_G)
                      -> "trail braking": freio entra na curva junto com o volante
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.models import Lap, Session
from core.sections import Corner, _smooth

BRAKE_ON_G = 0.12        # acima disso consideramos "freando"
LIGHT_BRAKE_G = 0.25     # pico abaixo disso = só alívio de pedal, sem frenagem forte
TRAIL_LAT_G = 0.80       # G lateral acima disso = kart já está virando forte (kart chega a ~1,9 g)
LOOKBACK_M = 40.0        # procura a frenagem até 40 m antes do início do trecho


def decel_series(dist: np.ndarray, speed_kmh: np.ndarray, glon: np.ndarray | None) -> np.ndarray:
    """Desaceleração em g (positivo = freando), suavizada em ~5 m."""
    if glon is not None and np.isfinite(glon).any():
        d = -np.nan_to_num(glon)
    else:
        v = _smooth(speed_kmh / 3.6, 7)
        d = -(v * np.gradient(v, dist)) / 9.81
    return _smooth(d, 5)


def trail_class(ratio: float, peak: float) -> str:
    if peak < LIGHT_BRAKE_G:
        return "Só alívio"
    if ratio >= 0.6:
        return "Trail forte"
    if ratio >= 0.3:
        return "Trail moderado"
    return "Freia reto"


def zone_metrics(dist, speed, decel, glat, time, c: Corner) -> dict:
    """Métricas da zona de frenagem de UMA volta numa curva (arrays na régua de distância)."""
    seg = (dist >= c.start_m) & (dist <= c.end_m)
    i_apex = int(np.flatnonzero(seg)[np.argmin(speed[seg])])
    win = np.flatnonzero((dist >= c.start_m - LOOKBACK_M) & (dist <= dist[i_apex]))
    i_peak = int(win[np.argmax(decel[win])])
    peak = float(decel[i_peak])

    i0 = i_peak
    while i0 > win[0] and decel[i0 - 1] >= BRAKE_ON_G:
        i0 -= 1
    i1 = i_peak
    while i1 < i_apex and decel[i1 + 1] >= BRAKE_ON_G:
        i1 += 1

    zone = slice(i0, i1 + 1)
    lat = np.abs(glat[zone]) if glat is not None else np.zeros(i1 - i0 + 1)
    braking = decel[zone] >= BRAKE_ON_G
    trail = braking & (lat >= TRAIL_LAT_G)
    step = float(np.median(np.diff(dist)))
    brake_dist = float(dist[i1] - dist[i0])
    t_peak = float(time[i_peak] - time[i0]) if time is not None else np.nan
    combined = np.sqrt(decel[zone] ** 2 + lat ** 2)
    ratio = float(trail.sum() / max(braking.sum(), 1))  # fração da frenagem feita já virando
    return {
        "brake_start_m": float(dist[i0]),
        "brake_end_m": float(dist[i1]),
        "brake_dist_m": brake_dist,
        "entry_kmh": float(speed[i0]),
        "min_kmh": float(speed[i_apex]),
        "apex_m": float(dist[i_apex]),
        "peak_decel_g": peak,
        "peak_at_m": float(dist[i_peak]),
        "time_to_peak_s": t_peak,
        "rate_gs": float(peak / t_peak) if t_peak and t_peak > 0 else np.nan,
        "trail_dist_m": float(trail.sum() * step),
        "trail_ratio": ratio,
        "peak_combined_g": float(combined.max()) if len(combined) else 0.0,
        "trail_class": trail_class(ratio, peak),
    }


@dataclass
class BrakingStats:
    corners: list[Corner]
    best: Lap
    best_zones: pd.DataFrame     # uma linha por curva (melhor volta)
    per_lap: pd.DataFrame        # uma linha por (volta comparável, curva)
    best_trace: pd.DataFrame     # dist, speed, decel, glat da melhor volta (para o gráfico)

    def repeatability(self) -> pd.DataFrame:
        """Por curva: dispersão do ponto de frenagem entre voltas (± m) e deslocamento médio vs melhor volta."""
        rows = []
        for c in self.corners:
            t = self.per_lap[self.per_lap["corner"] == c.number]
            ref = float(self.best_zones.loc[self.best_zones["corner"] == c.number, "brake_start_m"].iloc[0])
            off = t["brake_start_m"] - ref
            q1, q3 = np.percentile(t["brake_start_m"], [25, 75])
            rows.append({"corner": c.number, "curva": c.label,
                         # dispersão robusta (IQR/1,35 ≈ desvio-padrão sem ser puxado por uma volta fora)
                         "dispersao_m": float((q3 - q1) / 1.349),
                         "media_vs_melhor_m": float(off[t["lap"] != self.best.number].mean()) if len(t) > 1 else 0.0,
                         "pico_medio_g": float(t["peak_decel_g"].mean())})
        return pd.DataFrame(rows)


def compute_braking(session: Session, laps: list[Lap], best: Lap, corners: list[Corner],
                    comparisons: dict, best_profile: pd.DataFrame) -> BrakingStats:
    """comparisons: {nº da volta: LapComparison contra a melhor} (de corner_stats)."""
    bp = best_profile
    dist = bp["dist_m"].to_numpy()
    speed = bp["speed_ref"].to_numpy()
    decel = decel_series(dist, speed, bp["glon_ref"].to_numpy() if "glon_ref" in bp else None)
    glat = bp["glat_ref"].to_numpy() if "glat_ref" in bp else None
    t = bp["t_ref"].to_numpy()
    best_rows = [{"corner": c.number, "curva": c.label, **zone_metrics(dist, speed, decel, glat, t, c)}
                 for c in corners]

    rows = []
    for n, comp in comparisons.items():
        d = comp.data
        dd, sp = d["dist_m"].to_numpy(), d["speed_cmp"].to_numpy()
        de = decel_series(dd, sp, d["glon_cmp"].to_numpy() if "glon_cmp" in d else None)
        gl = d["glat_cmp"].to_numpy() if "glat_cmp" in d else None
        tt = d["t_cmp"].to_numpy()
        for c in corners:
            rows.append({"lap": n, "corner": c.number, "curva": c.label, **zone_metrics(dd, sp, de, gl, tt, c)})

    trace = pd.DataFrame({"dist_m": dist, "speed": speed, "decel": decel,
                          "glat": glat if glat is not None else np.zeros_like(dist)})
    return BrakingStats(corners=corners, best=best, best_zones=pd.DataFrame(best_rows),
                        per_lap=pd.DataFrame(rows), best_trace=trace)
