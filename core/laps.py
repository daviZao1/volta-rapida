"""
Etapa 2 — Separação e classificação de voltas.

As voltas vêm dos "Beacon Markers" do cabeçalho do Race Studio: são exatamente
os tempos de volta que o MyChron mostrou na pista.

Depois cada volta é classificada:
    Voltas muito diferentes (só para registrar ajuste/calibragem, nunca para análise):
    saida_box    -> trecho antes da 1ª passagem pela linha
    entrada_box  -> última volta, se lenta ou com parada
    box          -> parou mais de PIT_STOP_MIN_S no meio da sessão (ajuste/calibragem?)
    anomalia     -> distância diferente do normal ou quase parou (rodada? cortou pelo box?)
    lenta        -> mais de 107% da melhor volta, sem parada
    Voltas normais:
    anormal      -> mais de COMPARE_WINDOW_S (1 s) acima da melhor: algo aconteceu (tráfego, erro...)
    valida       -> até 1 s da melhor: COMPARÁVEL, entra na análise

Voltas não válidas ficam FORA da análise, mas o app pede ao piloto o que aconteceu.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import settings as cfg
from core.distance import add_distance
from core.models import Lap, Session


# ---------------------------------------------------------------------------
# 1. Passagens pela linha de chegada
# ---------------------------------------------------------------------------
def crossings_from_beacons(session: Session) -> list[float]:
    """Instantes (s) de passagem pela linha, segundo o cabeçalho do Race Studio."""
    markers = list(session.metadata.beacon_markers_s)
    t_end = float(session.data["time_s"].iloc[-1])
    # O último marcador costuma ser o fim da sessão, não uma passagem real.
    if markers and abs(markers[-1] - t_end) < 0.5:
        markers = markers[:-1]
    return markers


def crossings_from_gps(data: pd.DataFrame, line: dict, half_width_m: float = 15.0,
                       min_lap_s: float = 15.0) -> list[float]:
    """
    Passagens por uma linha de chegada virtual (GoPro não tem os marcadores do MyChron).
    line = {"lat", "lon", "heading"}: ponto da linha e sentido de marcha (graus, 0 = norte).
    Em metros em torno do ponto: 'along' = distância no sentido de marcha (negativo antes da
    linha); a passagem é quando 'along' troca de sinal perto da linha (|lateral| < half_width_m).
    O instante exato é interpolado entre as duas amostras.
    """
    from core.distance import to_local_xy
    x, y = to_local_xy(data["lat"].to_numpy(), data["lon"].to_numpy(), line["lat"], line["lon"])
    h = np.radians(line["heading"])
    along = x * np.sin(h) + y * np.cos(h)
    lateral = x * np.cos(h) - y * np.sin(h)
    t = data["time_s"].to_numpy()
    out: list[float] = []
    for k in range(1, len(t)):
        if along[k - 1] < 0 <= along[k] and abs(lateral[k]) < half_width_m:
            frac = -along[k - 1] / (along[k] - along[k - 1])
            tc = float(t[k - 1] + frac * (t[k] - t[k - 1]))
            if not out or tc - out[-1] > min_lap_s:
                out.append(tc)
    return out


def finish_line_at(data: pd.DataFrame, t: float) -> dict:
    """Linha de chegada no ponto onde o kart estava no instante t (rumo pelas posições vizinhas)."""
    from core.distance import to_local_xy
    i = int((data["time_s"] - t).abs().idxmin())
    j0, j1 = max(i - 3, 0), min(i + 3, len(data) - 1)
    lat0, lon0 = float(data["lat"].iloc[i]), float(data["lon"].iloc[i])
    x, y = to_local_xy(data["lat"].to_numpy()[[j0, j1]], data["lon"].to_numpy()[[j0, j1]], lat0, lon0)
    return {"lat": lat0, "lon": lon0, "heading": float(np.degrees(np.arctan2(x[1] - x[0], y[1] - y[0])))}


def auto_finish_line(data: pd.DataFrame) -> dict:
    """
    Sem linha salva: usa o ponto de maior velocidade (normalmente a reta principal).
    Os tempos de volta ficam certos para comparar voltas (é sempre o mesmo ponto), mas podem
    diferir alguns centésimos do cronometro oficial, que usa a linha de chegada real.
    """
    i = int(data["speed_kmh"].idxmax())
    return finish_line_at(data, float(data["time_s"].iloc[i]))


# ---------------------------------------------------------------------------
# 2. Montagem das voltas
# ---------------------------------------------------------------------------
def _longest_stop_s(speed: np.ndarray, dt: float) -> float:
    """Maior sequência contínua com o kart parado, em segundos."""
    best = run = 0
    for v in speed < cfg.STOP_SPEED_KMH:
        run = run + 1 if v else 0
        best = max(best, run)
    return best * dt


def build_laps(session: Session) -> list[Lap]:
    """Separa a sessão em voltas (pelos marcadores do MyChron) e classifica cada uma."""
    data = add_distance(session.data)
    session.data = data  # guarda dist_m para as próximas etapas
    crossings = crossings_from_beacons(session)

    t = data["time_s"].to_numpy()
    dt = float(np.median(np.diff(t)))
    bounds = [float(t[0])] + crossings + [float(t[-1])]

    laps: list[Lap] = []
    for n in range(1, len(bounds)):
        a, b = bounds[n - 1], bounds[n]
        m = (t >= a) & (t < b)
        if m.sum() < 2:
            continue
        seg = data.loc[m]
        laps.append(Lap(
            number=len(laps) + 1,
            start_s=a, end_s=b, lap_time_s=b - a,
            distance_m=float(seg["dist_m"].iloc[-1] - seg["dist_m"].iloc[0]),
            min_speed_kmh=float(seg["speed_kmh"].min()),
            max_stop_s=_longest_stop_s(seg["speed_kmh"].to_numpy(), dt),
        ))
    # GoPro: a gravação termina no meio de uma volta (não há passagem final pela linha)
    classify(laps, open_end=session.metadata.raw.get("Source", [""])[0] == "GoPro")
    return laps


def classify(laps: list[Lap], open_end: bool = False) -> None:
    """
    Define status/motivo/include de cada volta (altera a lista no lugar).
    open_end=True: o último trecho termina no fim da gravação (GoPro), então é sempre parcial.
    """
    if not laps:
        return
    if open_end and len(laps) > 1:
        last = laps.pop()
        classify(laps)
        last.status, last.reason, last.include = "parcial", "Volta incompleta: a gravação terminou no meio dela.", False
        laps.append(last)
        return
    # Voltas "completas" candidatas: todas menos o trecho inicial
    full = laps[1:] if len(laps) > 1 else laps
    median_dist = float(np.median([l.distance_m for l in full]))

    # Melhor volta só entre as que não pararam e têm distância normal
    clean = [l for l in full
             if l.max_stop_s < cfg.PIT_STOP_MIN_S
             and abs(l.distance_m - median_dist) <= cfg.DIST_TOLERANCE * median_dist
             and l.min_speed_kmh >= cfg.STOP_SPEED_KMH]
    best = min((l.lap_time_s for l in clean), default=min(l.lap_time_s for l in full))
    limit = best * cfg.SLOW_LAP_FACTOR

    for i, lap in enumerate(laps):
        is_first, is_last = i == 0, i == len(laps) - 1
        dist_off = abs(lap.distance_m - median_dist) / median_dist if median_dist else 0

        short = dist_off > 0.15 and lap.distance_m < median_dist   # trecho bem menor que uma volta
        if is_first and len(laps) > 1 and (short or lap.min_speed_kmh < cfg.STOP_SPEED_KMH):
            if lap.min_speed_kmh < cfg.STOP_SPEED_KMH:
                lap.status, lap.reason = "saida_box", "Trecho até a 1ª passagem pela linha."
            else:
                lap.status, lap.reason = "parcial", "Volta incompleta: a gravação começou no meio dela."
        elif is_last and short and lap.max_stop_s < cfg.PIT_STOP_MIN_S:
            lap.status, lap.reason = "parcial", "Volta incompleta: a gravação terminou no meio dela."
        elif is_last and (lap.max_stop_s >= cfg.PIT_STOP_MIN_S or lap.lap_time_s > limit):
            lap.status, lap.reason = "entrada_box", f"Última volta ({_fmt(lap.lap_time_s)}), terminou no box."
        elif lap.max_stop_s >= cfg.PIT_STOP_MIN_S:
            lap.status = "box"
            lap.reason = f"Ficou parado {lap.max_stop_s:.0f} s. Ajuste no kart ou calibragem?"
        elif dist_off > cfg.DIST_TOLERANCE or lap.min_speed_kmh < cfg.STOP_SPEED_KMH:
            lap.status = "anomalia"
            bits = []
            if dist_off > cfg.DIST_TOLERANCE:
                bits.append(f"distância {lap.distance_m:.0f} m (normal ≈ {median_dist:.0f} m)")
            if lap.min_speed_kmh < cfg.STOP_SPEED_KMH:
                bits.append(f"velocidade mínima {lap.min_speed_kmh:.1f} km/h")
            lap.reason = "; ".join(bits).capitalize() + ". Corte de pista? Rodada? Passou pelo box?"
        elif lap.lap_time_s > limit:
            lap.status = "lenta"
            lap.reason = f"{lap.lap_time_s / best:.0%} da melhor volta. Pneu frio? Bandeira? Só para registro de ajuste."
        elif lap.lap_time_s - best > cfg.COMPARE_WINDOW_S:
            lap.status = "anormal"
            lap.reason = (f"+{lap.lap_time_s - best:.3f} s da melhor (acima de {cfg.COMPARE_WINDOW_S:g} s). "
                          "Algo aconteceu: tráfego, erro, bandeira?")
        else:
            lap.status, lap.reason = "valida", ""
        lap.include = lap.status == "valida"


def best_lap(laps: list[Lap]) -> Lap | None:
    """Melhor volta entre as incluídas na análise."""
    inc = [l for l in laps if l.include]
    return min(inc, key=lambda l: l.lap_time_s) if inc else None


def lap_data(session: Session, lap: Lap) -> pd.DataFrame:
    """Dados de uma volta, com 'lap_dist_m' e 'lap_time_s' começando em zero (base das Etapas 3+)."""
    d = session.data
    seg = d[(d["time_s"] >= lap.start_s) & (d["time_s"] < lap.end_s)].copy()
    seg["lap_dist_m"] = seg["dist_m"] - seg["dist_m"].iloc[0]
    seg["lap_time_s"] = seg["time_s"] - lap.start_s
    return seg


def _fmt(sec: float) -> str:
    """56.851 -> '0:56.851'"""
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:06.3f}"


def laps_frame(laps: list[Lap]) -> pd.DataFrame:
    """Tabela de voltas para exibição."""
    from core.models import STATUS_LABEL
    best = best_lap(laps)
    rows = []
    for l in laps:
        rows.append({
            "volta": l.number,
            "tempo": _fmt(l.lap_time_s),
            "dif. melhor": ("🏆 melhor" if l is best else
                            "" if not best or l.status in ("saida_box", "parcial") else
                            f"{l.lap_time_s - best.lap_time_s:+.3f}"),
            "status": STATUS_LABEL[l.status],
            "na análise": "sim" if l.include else "não",
            "stint": l.stint,
            "distância (m)": round(l.distance_m),
            "vel. mín (km/h)": round(l.min_speed_kmh, 1),
            "motivo": l.reason,
        })
    return pd.DataFrame(rows)
